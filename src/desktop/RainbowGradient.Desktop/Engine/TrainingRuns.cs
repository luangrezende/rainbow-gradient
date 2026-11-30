using System.Globalization;
using System.Text.Json;

namespace RainbowGradient.Desktop.Engine;

public sealed record TrainingSummary(string Run, long Timesteps, double Minutes, double StepsPerSecond, int Episodes,
    double? EvalCheckpoints, double? BaselineAccelerate, double? BaselineRandom)
{
    public string Headline => string.Create(CultureInfo.GetCultureInfo("pt-BR"),
        $"{Run}: {Timesteps:N0} passos em {Minutes:0.#} min ({StepsPerSecond:0} passos/s), {Episodes:N0} episódios");

    public string Comparison
    {
        get
        {
            var ci = CultureInfo.GetCultureInfo("pt-BR");
            var model = EvalCheckpoints is { } e ? e.ToString("0.#", ci) : "sem avaliação";
            var acc = BaselineAccelerate is { } a ? a.ToString("0.#", ci) : "–";
            var rnd = BaselineRandom is { } r ? r.ToString("0.#", ci) : "–";
            return $"Checkpoints (mediana): modelo {model} · só acelera {acc} · aleatório {rnd}";
        }
    }
}

/// <summary>Lê os relatórios que o motor grava em &lt;dados&gt;/runs e &lt;dados&gt;/reports. Nada é calculado aqui.</summary>
public static class TrainingRuns
{
    public static TrainingSummary? Latest(string dataDir)
    {
        var runs = Path.Combine(dataDir, "runs");
        if (!Directory.Exists(runs))
        {
            return null;
        }
        var report = Directory.GetDirectories(runs)
            .Select(d => Path.Combine(d, "report.json"))
            .Where(File.Exists)
            .OrderByDescending(File.GetLastWriteTimeUtc)
            .FirstOrDefault();
        if (report is null)
        {
            return null;
        }
        using var doc = JsonDocument.Parse(File.ReadAllText(report));
        var r = doc.RootElement;
        var runDir = Path.GetDirectoryName(report)!;
        var reports = Path.Combine(dataDir, "reports");
        return new TrainingSummary(
            r.GetProperty("run").GetString() ?? "?",
            r.GetProperty("timesteps").GetInt64(),
            r.GetProperty("minutes").GetDouble(),
            r.GetProperty("steps_per_s").GetDouble(),
            r.GetProperty("episodes").GetInt32(),
            LatestCheckpoints(reports, "smk-eval-*.json", e => e.TryGetProperty("model", out var m) &&
                (m.GetString() ?? "").StartsWith(runDir, StringComparison.OrdinalIgnoreCase)),
            LatestCheckpoints(reports, "smk-baseline-accelerate-*.json", _ => true),
            LatestCheckpoints(reports, "smk-baseline-random-*.json", _ => true));
    }

    private static double? LatestCheckpoints(string folder, string pattern, Func<JsonElement, bool> accept)
    {
        if (!Directory.Exists(folder))
        {
            return null;
        }
        foreach (var file in Directory.GetFiles(folder, pattern).OrderByDescending(File.GetLastWriteTimeUtc))
        {
            using var doc = JsonDocument.Parse(File.ReadAllText(file));
            if (accept(doc.RootElement) && doc.RootElement.TryGetProperty("checkpoints_median", out var cp))
            {
                return cp.GetDouble();
            }
        }
        return null;
    }
}
