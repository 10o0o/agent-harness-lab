// Pi TypeScript entrypoint (`pi -e ./prototypes/pi-lean/index.ts`).
// Delegates directly to zero-dependency ESM modules in `./src/extension.mjs`
// so both Pi's `jiti` loader and native Node 22 (`node --test`) run without `node_modules`.
import registerPiLeanExtension from "./src/extension.mjs";

export { registerPiLeanExtension };
export default registerPiLeanExtension;
