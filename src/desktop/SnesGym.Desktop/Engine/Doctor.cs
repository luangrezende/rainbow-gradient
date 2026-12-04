using System.Diagnostics;
using System.Text;
using System.Text.Json;

namespace SnesGym.Desktop.Engine;

public enum CheckState
{
    Ok,
    Attention,
    Blocked,
}

public sealed record DoctorCheck(string Label, string Value, CheckState State)
{
    public bool IsOk => State == CheckState.Ok;
    public bool IsAttention => State == CheckState.Attention;
    public bool IsBlocked => State == CheckState.Blocked;
}

public static class DoctorReport
{
    private static readonly (string Key, string Label)[] Fields =
    [
        ("snes_gym", "Motor"),
        ("python", "Python"),
        ("gpu", "GPU"),
        ("torch", "PyTorch"),
        ("emuhawk", "EmuHawk"),
        ("games", "Jogos"),
        ("data", "Pasta de dados"),
    ];

    public static IReadOnlyList<DoctorCheck> Parse(string json)
    {
        using var doc = JsonDocument.Parse(json);
        var checks = new List<DoctorCheck>();
        foreach (var (key, label) in Fields)
        {
            if (doc.RootElement.TryGetProperty(key, out var el))
            {
                var value = el.ValueKind == JsonValueKind.String ? el.GetString() ?? "" : el.ToString();
                checks.Add(new DoctorCheck(label, value, StateOf(key, value)));
            }
        }
        return checks;
    }

    private static CheckState StateOf(string key, string value)
    {
        if (value.StartsWith("BLOCKED", StringComparison.Ordinal))
        {
            return CheckState.Blocked;
        }
        return key switch
        {
            "torch" when !value.Contains("cuda=sim", StringComparison.Ordinal) => CheckState.Attention,
            "gpu" when value.Contains("ausente", StringComparison.Ordinal) => CheckState.Attention,
            _ => CheckState.Ok,
        };
    }
}

public sealed record CliResult(int ExitCode, string Stdout, string Stderr)
{
    public const int Blocked = 3;

    public bool Ok => ExitCode == 0;

    /// <summary>Motivo legível de uma falha: o "reason"/"message" do JSON do motor, senão a última linha do stderr.</summary>
    public string Reason()
    {
        try
        {
            using var doc = JsonDocument.Parse(Stdout);
            foreach (var key in new[] { "reason", "message", "error" })
            {
                if (doc.RootElement.ValueKind == JsonValueKind.Object && doc.RootElement.TryGetProperty(key, out var el)
                    && el.GetString() is { Length: > 0 } text)
                {
                    return text;
                }
            }
        }
        catch (JsonException)
        {
        }
        var last = Stderr.Split('\n').Select(l => l.Trim()).LastOrDefault(l => l.Length > 0);
        return last ?? $"o motor saiu com {ExitCode}";
    }
}

public static class EngineProcess
{
    /// <summary>Comando curto com saída JSON (`snes-gym --json ...`).</summary>
    public static async Task<CliResult> RunJsonAsync(EngineInfo engine, IEnumerable<string> args, CancellationToken ct)
    {
        if (!engine.IsReady)
        {
            throw new InvalidOperationException(engine.Problem);
        }
        using var process = Process.Start(Piped(engine, ["--json", .. args]))
                            ?? throw new InvalidOperationException("O motor não abriu.");
        process.StandardInput.Close();
        var stdout = process.StandardOutput.ReadToEndAsync(ct);
        var stderr = process.StandardError.ReadToEndAsync(ct);
        await process.WaitForExitAsync(ct);
        return new CliResult(process.ExitCode, await stdout, await stderr);
    }

    /// <summary>Processo longo (treino): sem pipes, para não travar se ninguém ler a saída; segue vivo se o app fechar.</summary>
    public static ProcessStartInfo Detached(EngineInfo engine, IEnumerable<string> args)
    {
        var psi = Base(engine, args);
        return psi;
    }

    public static ProcessStartInfo Piped(EngineInfo engine, IEnumerable<string> args)
    {
        var psi = Base(engine, args);
        psi.RedirectStandardOutput = true;
        psi.RedirectStandardError = true;
        psi.RedirectStandardInput = true;
        psi.StandardOutputEncoding = Encoding.UTF8;
        psi.StandardErrorEncoding = Encoding.UTF8;
        return psi;
    }

    private static ProcessStartInfo Base(EngineInfo engine, IEnumerable<string> args)
    {
        var psi = new ProcessStartInfo(engine.Executable!)
        {
            WorkingDirectory = engine.RepoRoot!,
            UseShellExecute = false,
            CreateNoWindow = true,
        };
        foreach (var a in args)
        {
            psi.ArgumentList.Add(a);
        }
        psi.Environment["PYTHONIOENCODING"] = "utf-8";
        return psi;
    }
}
