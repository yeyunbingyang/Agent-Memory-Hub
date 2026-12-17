//! Cross-platform Path Resolver (Rust std only, zero external crates).
//! Priority: CLI arg > Env var > Portable/local-dev (real write probe) > OS userData.

use std::env;
use std::fs;
use std::path::{Path, PathBuf};

#[derive(Debug, Clone)]
pub struct RuntimePaths {
    pub root: PathBuf,
    pub mode: &'static str,
    pub state: PathBuf,
    pub inputs: PathBuf,
    pub outputs: PathBuf,
    pub cache: PathBuf,
    pub logs: PathBuf,
    pub build: PathBuf,
    pub dist: PathBuf,
}

impl RuntimePaths {
    pub fn from_root(root: PathBuf, mode: &'static str) -> Self {
        Self {
            state: root.join("state"),
            inputs: root.join("inputs"),
            outputs: root.join("outputs"),
            cache: root.join("cache"),
            logs: root.join("logs"),
            build: root.join("build"),
            dist: root.join("dist"),
            root,
            mode,
        }
    }
}

pub fn is_dir_writable(dir: &Path) -> bool {
    if fs::create_dir_all(dir).is_err() {
        return false;
    }
    let probe = dir.join(format!(".write_probe_{}", std::process::id()));
    if fs::write(&probe, b"ok").is_err() {
        return false;
    }
    let _ = fs::remove_file(&probe);
    true
}

pub fn is_c_drive(target: &Path) -> bool {
    let resolved = fs::canonicalize(target).unwrap_or_else(|_| target.to_path_buf());
    let s = resolved.to_string_lossy();
    let stripped = s.strip_prefix(r"\\?\").unwrap_or(&s);
    stripped
        .get(0..2)
        .map(|p| p.eq_ignore_ascii_case("C:"))
        .unwrap_or(false)
}

pub fn validate_bulk_output_dir(target: &Path) -> Result<(), String> {
    if is_c_drive(target) {
        return Err(format!(
            "Bulk output/download path cannot target C: drive: {}",
            target.display()
        ));
    }
    Ok(())
}

fn default_os_userdata(app_name: &str) -> PathBuf {
    #[cfg(target_os = "windows")]
    {
        let base = env::var_os("LOCALAPPDATA")
            .or_else(|| env::var_os("APPDATA"))
            .map(PathBuf::from)
            .unwrap_or_else(env::temp_dir);
        base.join(app_name)
    }
    #[cfg(target_os = "macos")]
    {
        let home = env::var_os("HOME").map(PathBuf::from).unwrap_or_else(env::temp_dir);
        home.join("Library").join("Application Support").join(app_name)
    }
    #[cfg(all(not(target_os = "windows"), not(target_os = "macos")))]
    {
        let base = env::var_os("XDG_DATA_HOME")
            .map(PathBuf::from)
            .unwrap_or_else(|| {
                env::var_os("HOME")
                    .map(PathBuf::from)
                    .unwrap_or_else(env::temp_dir)
                    .join(".local")
                    .join("share")
            });
        base.join(app_name)
    }
}

pub fn resolve_runtime_paths(
    app_name: &str,
    env_prefix: &str,
    project_or_exe_dir: &Path,
    cli_runtime_dir: Option<&Path>,
    packaged: bool,
) -> RuntimePaths {
    if let Some(cli) = cli_runtime_dir {
        return RuntimePaths::from_root(cli.to_path_buf(), "cli");
    }
    if let Ok(env_val) = env::var(format!("{}_RUNTIME_DIR", env_prefix))
        .or_else(|_| env::var(format!("{}_DATA_DIR", env_prefix)))
    {
        if !env_val.trim().is_empty() {
            return RuntimePaths::from_root(PathBuf::from(env_val), "env");
        }
    }
    let local_runtime = project_or_exe_dir.join("runtime");
    let portable_flag = project_or_exe_dir.join("portable.flag");
    if !packaged || portable_flag.exists() || local_runtime.exists() {
        if is_dir_writable(&local_runtime) {
            let mode = if packaged || portable_flag.exists() {
                "portable"
            } else {
                "local-dev"
            };
            return RuntimePaths::from_root(local_runtime, mode);
        }
    }
    RuntimePaths::from_root(default_os_userdata(app_name), "os-userdata")
}
