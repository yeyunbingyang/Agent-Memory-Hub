import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Locale;

/**
 * Cross-platform Path Resolver (Java 17+, zero dependencies).
 * Priority: CLI arg > Env var > Portable/local-dev (real write probe) > OS userData.
 */
public record AppPaths(
        Path root,
        String mode,
        Path state,
        Path inputs,
        Path outputs,
        Path cache,
        Path logs,
        Path build,
        Path dist
) {
    public static AppPaths fromRoot(Path root, String mode) {
        Path abs = root.toAbsolutePath().normalize();
        return new AppPaths(
                abs, mode,
                abs.resolve("state"),
                abs.resolve("inputs"),
                abs.resolve("outputs"),
                abs.resolve("cache"),
                abs.resolve("logs"),
                abs.resolve("build"),
                abs.resolve("dist")
        );
    }

    public static AppPaths resolve(
            String appName,
            String envPrefix,
            Path projectOrExeDir,
            Path cliRuntimeDir,
            boolean packaged
    ) {
        if (cliRuntimeDir != null) {
            return fromRoot(cliRuntimeDir, "cli");
        }
        String envVal = System.getenv(envPrefix + "_RUNTIME_DIR");
        if (envVal == null || envVal.isBlank()) {
            envVal = System.getenv(envPrefix + "_DATA_DIR");
        }
        if (envVal != null && !envVal.isBlank()) {
            return fromRoot(Path.of(envVal), "env");
        }

        Path localRuntime = projectOrExeDir.resolve("runtime");
        Path portableFlag = projectOrExeDir.resolve("portable.flag");
        if (!packaged || Files.exists(portableFlag) || Files.exists(localRuntime)) {
            if (isDirWritable(localRuntime)) {
                String mode = (packaged || Files.exists(portableFlag)) ? "portable" : "local-dev";
                return fromRoot(localRuntime, mode);
            }
        }
        return fromRoot(defaultOsUserData(appName), "os-userdata");
    }

    public static boolean isDirWritable(Path dir) {
        try {
            Files.createDirectories(dir);
            Path probe = dir.resolve(".write_probe_" + ProcessHandle.current().pid());
            Files.writeString(probe, "ok", StandardCharsets.UTF_8);
            Files.deleteIfExists(probe);
            return true;
        } catch (IOException e) {
            return false;
        }
    }

    public static boolean isCDrive(Path target) {
        Path resolved = resolveRealOrNearest(target.toAbsolutePath().normalize());
        String s = resolved.toString();
        if (s.startsWith("\\\\?\\")) {
            s = s.substring(4);
        }
        return s.length() >= 2 && s.substring(0, 2).toUpperCase(Locale.ROOT).equals("C:");
    }

    public static void validateBulkOutputDir(Path target) {
        if (isCDrive(target)) {
            throw new IllegalArgumentException("Bulk output/download path cannot target C: drive: " + target);
        }
    }

    private static Path resolveRealOrNearest(Path path) {
        try {
            return path.toRealPath();
        } catch (IOException e) {
            Path parent = path.getParent();
            if (parent == null) {
                return path;
            }
            return resolveRealOrNearest(parent).resolve(path.getFileName());
        }
    }

    private static Path defaultOsUserData(String appName) {
        String os = System.getProperty("os.name", "").toLowerCase(Locale.ROOT);
        if (os.contains("win")) {
            String base = System.getenv("LOCALAPPDATA");
            if (base == null || base.isBlank()) {
                base = System.getenv("APPDATA");
            }
            return Path.of(base != null ? base : System.getProperty("java.io.tmpdir"), appName);
        }
        if (os.contains("mac")) {
            return Path.of(System.getProperty("user.home"), "Library", "Application Support", appName);
        }
        String xdg = System.getenv("XDG_DATA_HOME");
        Path base = (xdg != null && !xdg.isBlank()) ? Path.of(xdg) : Path.of(System.getProperty("user.home"), ".local", "share");
        return base.resolve(appName);
    }
}
