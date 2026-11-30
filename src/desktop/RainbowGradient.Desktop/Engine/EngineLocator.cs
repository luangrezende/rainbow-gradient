namespace RainbowGradient.Desktop.Engine;

/// <summary>Onde está o motor Python. Problem preenchido quando não dá para usar (tela de erro, não exceção).</summary>
public sealed record EngineInfo(string? RepoRoot, string? Executable, string? Problem)
{
    public bool IsReady => Problem is null;

    public string? PendingFile => RepoRoot is null ? null : Path.Combine(RepoRoot, "PENDENCIAS.md");
}

public static class EngineLocator
{
    public const string RepoOverrideVariable = "RAINBOW_GRADIENT_REPO";

    public static EngineInfo Find(string startDirectory)
    {
        var root = Environment.GetEnvironmentVariable(RepoOverrideVariable) is { Length: > 0 } fromEnv && IsRepo(fromEnv)
            ? fromEnv
            : WalkUp(startDirectory);
        if (root is null)
        {
            return new EngineInfo(null, null,
                $"Repositório rainbow-gradient não encontrado acima de {startDirectory}. Defina {RepoOverrideVariable}.");
        }
        var exe = Path.Combine(root, ".venv", "Scripts", "rainbow-gradient.exe");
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
        return File.Exists(pyproject) && File.ReadAllText(pyproject).Contains("name = \"rainbow-gradient\"", StringComparison.Ordinal);
    }
}
