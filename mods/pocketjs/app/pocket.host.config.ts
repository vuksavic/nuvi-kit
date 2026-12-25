import { defineHostConfig } from "@pocketjs/framework/host-config";

export default defineHostConfig({
  host: "./pocket.host.json",
  app: {
    id: "nuvi-kit.dashboard",
    title: "nuvi dashboard",
    version: "0.1.0",
    entry: "main.tsx",
    output: "nuvi-dashboard",
    framework: "solid",
    viewport: { fixed: { logical: [320, 240], presentation: "native" } },
    features: ["text.glyphs.baked", "input.buttons"],
    aot: true,
    model: "compiled",
  },
});
