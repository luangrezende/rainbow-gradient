namespace SnesGym.Desktop.Engine;

/// <summary>Onde está o motor Python. Problem preenchido quando não dá para usar (estado de erro na tela, não exceção).</summary>
public sealed record EngineInfo(string? RepoRoot, string? Executable, string? Problem)
{
    public bool IsReady => Problem is null;

    public static EngineInfo Missing(string problem) => new(null, null, problem);
}

public static class EngineLocator
{
    public const string RepoVariable = "SNES_GYM_REPO";
    public const string HomeVariable = "SNES_GYM_HOME";

    public static string DataHome() =>
        Environment.GetEnvironmentVariable(HomeVariable) is { Length: > 0 } home
            ? home
            : Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "SnesGym");

    public static EngineInfo Find(string startDirectory)
    {
        var root = Environment.GetEnvironmentVariable(RepoVariable) is { Length: > 0 } fromEnv && IsRepo(fromEnv)
            ? fromEnv
            : WalkUp(startDirectory);
        if (root is null)
        {
            return EngineInfo.Missing($"Repositório snes-gym não encontrado acima de {startDirectory}. Defina {RepoVariable}.");
        }
        var exe = Path.Combine(root, ".venv", "Scripts", "snes-gym.exe");
        return File.Exists(exe)
            ? new EngineInfo(root, exe, null)
            : new EngineInfo(root, null, "Ambiente Python ausente: rode run.cmd na raiz do repositório.");
    }

    private static string? WalkUp(string start)
    {
        for (var dir = new DirectoryInfo(start); dir is not null; dir = dir.Parent)
        {
            if (IsRepo(dir.FullName))
            {
                return dir.FullName;
            }
        }
        return null;
    }

    private static bool IsRepo(string dir)
    {
        var pyproject = Path.Combine(dir, "pyproject.toml");
        return File.Exists(pyproject) && File.ReadAllText(pyproject).Contains("name = \"snes-gym\"", StringComparison.Ordinal);
    }
}
