/**
 * Cross-platform Path Resolver (Node.js / TypeScript, zero dependencies).
 * Priority: CLI arg > Env var > Portable/local-dev (real write probe) > OS userData.
 */
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

export type RuntimeMode = "cli" | "env" | "portable" | "local-dev" | "os-userdata";

export interface RuntimePaths {
  root: string;
  mode: RuntimeMode;
  state: string;
  inputs: string;
  outputs: string;
  cache: string;
  logs: string;
  build: string;
  dist: string;
}

export function isCDrive(targetPath: string): boolean {
  let resolved = path.resolve(targetPath);
  try {
    resolved = fs.realpathSync(resolved);
  } catch {
    // If leaf does not exist yet, resolve nearest existing parent
    let parent = path.dirname(resolved);
    while (parent && parent !== path.dirname(parent) && !fs.existsSync(parent)) {
      parent = path.dirname(parent);
    }
    if (fs.existsSync(parent)) {
      resolved = path.join(fs.realpathSync(parent), path.relative(parent, resolved));
    }
  }
  const clean = resolved.startsWith("\\\\?\\") ? resolved.slice(4) : resolved;
  return /^[Cc]:/.test(clean);
}

export function isDirWritable(dir: string): boolean {
  try {
    fs.mkdirSync(dir, { recursive: true });
    const probe = path.join(dir, `.write_probe_${process.pid}`);
    fs.writeFileSync(probe, "ok", "utf8");
    fs.unlinkSync(probe);
    return true;
  } catch {
    return false;
  }
}

function defaultOsUserData(appName: string): string {
  if (process.platform === "win32") {
    const base = process.env.LOCALAPPDATA || process.env.APPDATA || os.tmpdir();
    return path.join(base, appName);
  }
  if (process.platform === "darwin") {
    return path.join(os.homedir(), "Library", "Application Support", appName);
  }
  const xdg = process.env.XDG_DATA_HOME || path.join(os.homedir(), ".local", "share");
  return path.join(xdg, appName);
}

function buildPaths(root: string, mode: RuntimeMode): RuntimePaths {
  const abs = path.resolve(root);
  return {
    root: abs,
    mode,
    state: path.join(abs, "state"),
    inputs: path.join(abs, "inputs"),
    outputs: path.join(abs, "outputs"),
    cache: path.join(abs, "cache"),
    logs: path.join(abs, "logs"),
    build: path.join(abs, "build"),
    dist: path.join(abs, "dist"),
  };
}

export function resolveRuntimePaths(opts: {
  appName: string;
  envPrefix: string;
  projectOrExeDir: string;
  cliRuntimeDir?: string;
  packaged?: boolean;
}): RuntimePaths {
  if (opts.cliRuntimeDir) {
    return buildPaths(opts.cliRuntimeDir, "cli");
  }
  const envVal = process.env[`${opts.envPrefix}_RUNTIME_DIR`] || process.env[`${opts.envPrefix}_DATA_DIR`];
  if (envVal) {
    return buildPaths(envVal, "env");
  }
  const localRuntime = path.join(opts.projectOrExeDir, "runtime");
  const portableFlag = path.join(opts.projectOrExeDir, "portable.flag");
  if (!opts.packaged || fs.existsSync(portableFlag) || fs.existsSync(localRuntime)) {
    if (isDirWritable(localRuntime)) {
      const mode: RuntimeMode = opts.packaged || fs.existsSync(portableFlag) ? "portable" : "local-dev";
      return buildPaths(localRuntime, mode);
    }
  }
  return buildPaths(defaultOsUserData(opts.appName), "os-userdata");
}

export function validateBulkOutputDir(targetPath: string): void {
  if (isCDrive(targetPath)) {
    throw new Error(`Bulk output/download path cannot target C: drive: ${targetPath}`);
  }
}
