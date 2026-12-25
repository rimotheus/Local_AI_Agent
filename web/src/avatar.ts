import { Application, Ticker } from "pixi.js";
import { Live2DModel } from "@naari3/pixi-live2d-display/cubism5";

export type Mood = "neutral" | "thinking" | "curious" | "happy" | "sad" | "surprised" | "angry";

// Model-specific mapping. Mao's expressions are unnamed, so these were picked from their parameters.
const EXPRESSIONS: Record<Mood, string> = {
  neutral: "exp_01", thinking: "exp_03", curious: "exp_04", happy: "exp_02", sad: "exp_05",
  surprised: "exp_07", angry: "exp_08",
};

export async function createAvatar(host: HTMLElement) {
  const app = new Application();
  await app.init({ resizeTo: host, backgroundAlpha: 0, antialias: true, preference: "webgl",
    powerPreference: "low-power", autoDensity: true, resolution: Math.min(devicePixelRatio, 1.5) });
  host.replaceChildren(app.canvas);
  // The renderer looks up window.app; without it, it silently draws nothing.
  (window as any).app = app;
  app.ticker.maxFPS = Ticker.shared.maxFPS = 30; // leave GPU time for the model

  const model = await Live2DModel.from("/models/Mao/Mao.model3.json",
    { ticker: Ticker.shared, autoFocus: false, autoHitTest: false });
  // Cubism Core 6 (SDK 5-r.5 and later) moved renderOrders; this renderer still reads the old field.
  const raw = (model.internalModel as any).coreModel._model;
  if (!raw.drawables.renderOrders && raw.getRenderOrders) {
    Object.defineProperty(raw.drawables, "renderOrders", { get: () => raw.getRenderOrders() });
  }
  app.stage.addChild(model);
  const width = model.width, height = model.height;
  const fit = () => {
    const scale = Math.min(app.screen.width / width, app.screen.height / height);
    model.scale.set(scale);
    model.position.set((app.screen.width - width * scale) / 2, app.screen.height - height * scale);
  };
  app.renderer.on("resize", fit);
  fit();
  // Lip sync: write the mouth value after motions and expressions, just before drawing.
  const json = await (await fetch("/models/Mao/Mao.model3.json")).json();
  const lips: string[] = json.Groups?.find((g: { Name: string }) => g.Name === "LipSync")?.Ids ?? [];
  let mouth: number | null = null;
  const internal = model.internalModel!;
  internal.on("beforeModelUpdate", () => {
    if (mouth === null) return;
    const core = internal.coreModel as { setParameterValueById(id: string, value: number): void };
    for (const id of lips) core.setParameterValueById(id, mouth);
  });
  let spinning = false;
  // Idle life: her eyes follow the pointer, and drift when it has been still.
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
  return {
    play: (name: string) => {
      if (name === "cast") return void model.motion("TapBody", undefined, 3);
      if (name !== "spin" || spinning) return;
      spinning = true;
      const scale = model.scale.x, x = model.x;
      const offset = (0.5 - model.anchor.x) * (model.width / scale) * scale;
      const start = performance.now();
      const step = () => {
        const t = Math.min((performance.now() - start) / 1200, 1);
        const turn = Math.cos(t * Math.PI * 2);   // flat "paper" turn
        model.scale.x = scale * turn;
        model.x = x + offset - offset * turn;
        if (t === 1) { app.ticker.remove(step); spinning = false; }
      };
      app.ticker.add(step);
    },
    setMood: (mood: Mood) => void model.expression(EXPRESSIONS[mood]),
    setMouth: (value: number | null) => { mouth = value; },
  };
}
