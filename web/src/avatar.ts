import { Application, Container, Ticker } from "pixi.js";
import { Live2DModel } from "@naari3/pixi-live2d-display/cubism5";

export type Mood = "neutral" | "thinking" | "curious" | "happy" | "sad" | "surprised" | "angry" | "shy";

// Model-specific mapping. Change these if an expression looks wrong on your screen.
const EXPRESSIONS: Record<Mood, string> = {
  neutral: "exp_01", thinking: "exp_03", curious: "exp_04", happy: "exp_02",
  sad: "exp_05", surprised: "exp_07", angry: "exp_08", shy: "exp_06",
};
const CAST_SECONDS = [3.47, 4.4, 4.2, 7.8, 9.37, 9.23];   // Mao's TapBody motions loop

// Choreography: t runs 0..1. x and y are fractions of the panel, turn is a horizontal flip.
type Pose = { x?: number; y?: number; tilt?: number; turn?: number };
const wave = (t: number, n: number) => Math.sin(t * Math.PI * 2 * n);
const MOVES: Record<string, { seconds: number; pose(t: number): Pose }> = {
  spin: { seconds: 1.2, pose: (t) => ({ turn: Math.cos(t * Math.PI * 2) }) },
  sway: { seconds: 3, pose: (t) => ({ x: 0.04 * wave(t, 2), tilt: 0.04 * wave(t, 2) }) },
  bounce: { seconds: 1.6, pose: (t) => ({ y: -0.05 * Math.abs(wave(t, 2)) }) },
  dance: { seconds: 8, pose: (t) => ({ x: 0.08 * wave(t, 3), y: -0.04 * Math.abs(wave(t, 6)),
    tilt: 0.07 * wave(t, 3), turn: t > 0.75 ? Math.cos((t - 0.75) * Math.PI * 8) : 1 }) },
};

export async function createAvatar(host: HTMLElement) {
  const app = new Application();
  await app.init({ resizeTo: host, backgroundAlpha: 0, antialias: true, preference: "webgl",
    powerPreference: "low-power", autoDensity: true, resolution: Math.min(devicePixelRatio, 1.5) });
  host.replaceChildren(app.canvas);
  (window as any).app = app;            // the renderer draws nothing without this
  app.ticker.maxFPS = Ticker.shared.maxFPS = 30;

  const model = await Live2DModel.from("/models/Mao/Mao.model3.json",
    { ticker: Ticker.shared, autoFocus: false, autoHitTest: false });
  const raw = (model.internalModel as any).coreModel._model;   // Cubism Core 6 compatibility
  if (!raw.drawables.renderOrders && raw.getRenderOrders) {
    Object.defineProperty(raw.drawables, "renderOrders", { get: () => raw.getRenderOrders() });
  }
  const rig = new Container();          // moves animate the rig, never the fitted model
  rig.addChild(model);
  app.stage.addChild(rig);
  const width = model.width, height = model.height;
  const rest = () => {
    rig.pivot.set(app.screen.width / 2, app.screen.height);
    rig.position.set(app.screen.width / 2, app.screen.height);
    rig.scale.set(1);
    rig.rotation = 0;
  };
  const fit = () => {
    const scale = Math.min(app.screen.width / width, app.screen.height / height);
    model.scale.set(scale);
    model.position.set((app.screen.width - width * scale) / 2, app.screen.height - height * scale);
    rest();
  };
  app.renderer.on("resize", fit);
  fit();

  let move: { name: string; start: number } | null = null;
  let castTimer = 0;
  app.ticker.add(() => {
    if (!move) return;
    const { seconds, pose } = MOVES[move.name];
    const t = (performance.now() - move.start) / (seconds * 1000);
    rest();
    if (t >= 1) { move = null; return; }
    const p = pose(t);
    rig.x += (p.x ?? 0) * app.screen.width;
    rig.y += (p.y ?? 0) * app.screen.height;
    rig.rotation = p.tilt ?? 0;
    rig.scale.x = p.turn ?? 1;
  });
  const still = () => {
    move = null;
    clearTimeout(castTimer);
    rest();
    model.internalModel?.motionManager.stopAllMotions();      // idle resumes by itself
  };
  const play = (name: string) => {
    still();
    if (name in MOVES) { move = { name, start: performance.now() }; return; }
    if (name !== "cast") return;
    const i = Math.floor(Math.random() * CAST_SECONDS.length);
    void model.motion("TapBody", i, 3);
    castTimer = window.setTimeout(still, CAST_SECONDS[i] * 1000);
  };

  // Eyes follow the pointer and drift when it is still.
  let lastMove = 0;
  window.addEventListener("pointermove", (e) => {
    lastMove = Date.now();
    const box = app.canvas.getBoundingClientRect();
    model.focus(e.clientX - box.left, e.clientY - box.top);
  });
  window.setInterval(() => {
    if (Date.now() - lastMove > 4000)
      model.focus(app.screen.width * Math.random(), app.screen.height * (0.1 + Math.random() * 0.4));
  }, 3500);

  const json = await (await fetch("/models/Mao/Mao.model3.json")).json();
  const lips: string[] = json.Groups?.find((g: { Name: string }) => g.Name === "LipSync")?.Ids ?? [];
  let mouth: number | null = null;
  const internal = model.internalModel!;
  internal.on("beforeModelUpdate", () => {
    if (mouth === null) return;
    const core = internal.coreModel as { setParameterValueById(id: string, value: number): void };
    for (const id of lips) core.setParameterValueById(id, mouth);
  });

  return {
    play, still,
    setMood: (mood: Mood) => void model.expression(EXPRESSIONS[mood] ?? "exp_01"),
    setMouth: (value: number | null) => { mouth = value; },
    react: (mood: Mood, level: number) => {       // strong feelings move the body
      void model.expression(EXPRESSIONS[mood] ?? "exp_01");
      if (level < 3 || move) return;
      if (mood === "happy" || mood === "surprised") play("bounce");
      if (mood === "sad" || mood === "shy") play("sway");
    },
  };
}
