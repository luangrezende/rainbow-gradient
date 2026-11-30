using System.Diagnostics;
using System.Text;
using System.Text.Json;

namespace RainbowGradient.Desktop.Engine;

public enum CheckState
{
    Ok,
    Attention,
    Blocked,
}

public sealed record DoctorCheck(string Label, string Value, CheckState State);

public sealed record DoctorReport(IReadOnlyList<DoctorCheck> Checks, bool IntegrationBlocked)
{
    private static readonly (string Key, string Label)[] Fields =
    [
        ("rainbow-gradient", "Motor"),
        ("python", "Python"),
        ("gpu", "GPU"),
        ("torch", "PyTorch"),
        ("emuhawk", "EmuHawk"),
        ("rom", "ROM do jogo"),
        ("integração", "Integração com o jogo"),
        ("dados", "Pasta de dados"),
    ];

    public static DoctorReport Parse(string json)
    {
        using var doc = JsonDocument.Parse(json);
        var checks = new List<DoctorCheck>();
        foreach (var (key, label) in Fields)
        {
            if (!doc.RootElement.TryGetProperty(key, out var el))
            {
                continue;
            }
            var value = el.ValueKind == JsonValueKind.String ? el.GetString() ?? "" : el.ToString();
            checks.Add(new DoctorCheck(label, value, StateOf(key, value)));
        }
        var blocked = doc.RootElement.TryGetProperty("integração", out var integ) && integ.GetString() == "BLOCKED";
        return new DoctorReport(checks, blocked);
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

public static class DoctorRunner
{
    public static async Task<DoctorReport> RunAsync(EngineInfo engine, CancellationToken ct)
    {
        if (!engine.IsReady)
        {
            throw new InvalidOperationException(engine.Problem);
        }
        var psi = EngineProcess.StartInfo(engine, ["--json", "doctor"]);
        using var process = Process.Start(psi) ?? throw new InvalidOperationException("O motor não abriu.");
        var stdout = process.StandardOutput.ReadToEndAsync(ct);
        var stderr = process.StandardError.ReadToEndAsync(ct);
        await process.WaitForExitAsync(ct);
        // 3 = BLOCKED: diagnóstico válido, só diz que falta algo.
        if (process.ExitCode is not (0 or 3))
        {
            throw new InvalidOperationException($"doctor saiu com {process.ExitCode}: {(await stderr).Trim()}");
        }
        return DoctorReport.Parse(await stdout);
    }
}

public static class EngineProcess
{
    /// <summary>Processo longo (treino): sem pipes, para não travar se ninguém ler a saída; segue vivo se o app fechar.</summary>
    public static ProcessStartInfo Detached(EngineInfo engine, IEnumerable<string> args)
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

    public static ProcessStartInfo StartInfo(EngineInfo engine, IEnumerable<string> args)
    {
        var psi = new ProcessStartInfo(engine.Executable!)
        {
            WorkingDirectory = engine.RepoRoot!,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            RedirectStandardInput = true,
            UseShellExecute = false,
            CreateNoWindow = true,
            StandardOutputEncoding = Encoding.UTF8,
            StandardErrorEncoding = Encoding.UTF8,
        };
        foreach (var a in args)
        {
            psi.ArgumentList.Add(a);
        }
        psi.Environment["PYTHONIOENCODING"] = "utf-8";
        return psi;
    }
}
