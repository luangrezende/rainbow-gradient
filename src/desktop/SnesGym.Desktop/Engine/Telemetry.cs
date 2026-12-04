using System.Text;
using System.Text.Json;
using System.Text.Json.Serialization;

namespace SnesGym.Desktop.Engine;

public static class TelemetryFormat
{
    public const int Version = 2;
}

/// <summary>Decisão da policy num passo: mesmo formato no live.json do treino e nos workers watch/play.</summary>
public record DecisionSnapshot
{
    [JsonPropertyName("episode")] public int Episode { get; init; }
    [JsonPropertyName("step")] public int Step { get; init; }
    [JsonPropertyName("action")] public int Action { get; init; }
    [JsonPropertyName("action_label")] public string ActionLabel { get; init; } = "";
    [JsonPropertyName("buttons")] public string[] Buttons { get; init; } = [];
    [JsonPropertyName("probs")] public ActionProbability[] Probs { get; init; } = [];
    [JsonPropertyName("value")] public double Value { get; init; }
    [JsonPropertyName("reward_terms")] public Dictionary<string, double> RewardTerms { get; init; } = [];
    [JsonPropertyName("episode_terms")] public Dictionary<string, double> EpisodeTerms { get; init; } = [];
    [JsonPropertyName("progress")] public double Progress { get; init; }
    [JsonPropertyName("signals")] public Dictionary<string, double> Signals { get; init; } = [];
    [JsonPropertyName("active")] public string[] Active { get; init; } = [];
    [JsonPropertyName("flags")] public string[] Flags { get; init; } = [];
}

public sealed record ActionProbability([property: JsonPropertyName("label")] string Label, [property: JsonPropertyName("p")] double P);

/// <summary>live.json do treino: a decisão achatada junto com o andamento e as imagens.</summary>
public sealed record LiveTraining : DecisionSnapshot
{
    [JsonPropertyName("v")] public int Version { get; init; }
    [JsonPropertyName("timesteps")] public long Timesteps { get; init; }
    [JsonPropertyName("steps_per_s")] public double StepsPerSecond { get; init; }
    [JsonPropertyName("raw_png")] public string? RawPng { get; init; }
    [JsonPropertyName("net_png")] public string? NetPng { get; init; }
    [JsonPropertyName("viewport")] public double[]? Viewport { get; init; }
    [JsonPropertyName("reward_revision")] public int RewardRevision { get; init; }
    [JsonPropertyName("reward_error")] public string? RewardError { get; init; }
}

public sealed record EpisodeRecord
{
    [JsonPropertyName("episode")] public int Episode { get; init; }
    [JsonPropertyName("timesteps")] public long Timesteps { get; init; }
    [JsonPropertyName("reward")] public double Reward { get; init; }
    [JsonPropertyName("steps")] public int Steps { get; init; }
    [JsonPropertyName("progress")] public double Progress { get; init; }
    [JsonPropertyName("outcome")] public string Outcome { get; init; } = "";
    [JsonPropertyName("terms")] public Dictionary<string, double> Terms { get; init; } = [];
    [JsonPropertyName("term_steps")] public Dictionary<string, int> TermSteps { get; init; } = [];
    [JsonPropertyName("reward_revision")] public int RewardRevision { get; init; }
}

public sealed record UpdateRecord
{
    [JsonPropertyName("timesteps")] public long Timesteps { get; init; }
    [JsonPropertyName("entropy_loss")] public double EntropyLoss { get; init; }
    [JsonPropertyName("value_loss")] public double ValueLoss { get; init; }
    [JsonPropertyName("approx_kl")] public double ApproxKl { get; init; }
}

public sealed record RewardChange
{
    [JsonPropertyName("revision")] public int Revision { get; init; }
    [JsonPropertyName("timesteps")] public long Timesteps { get; init; }
}

public sealed record RewardMeta([property: JsonPropertyName("label")] string Label);

public sealed record RunMeta
{
    [JsonPropertyName("run")] public string Run { get; init; } = "";
    [JsonPropertyName("game")] public string Game { get; init; } = "";
    [JsonPropertyName("game_name")] public string GameName { get; init; } = "";
    [JsonPropertyName("started")] public double Started { get; init; }
    [JsonPropertyName("minutes_budget")] public double MinutesBudget { get; init; }
    [JsonPropertyName("resumed_from")] public string? ResumedFrom { get; init; }
    [JsonPropertyName("progress_label")] public string ProgressLabel { get; init; } = "";
    [JsonPropertyName("rewards")] public Dictionary<string, RewardMeta> Rewards { get; init; } = [];
}

public sealed record RunEnd
{
    [JsonPropertyName("timesteps")] public long Timesteps { get; init; }
    [JsonPropertyName("minutes")] public double Minutes { get; init; }
    [JsonPropertyName("stopped_by_user")] public bool StoppedByUser { get; init; }
    [JsonPropertyName("error")] public string? Error { get; init; }
}

/// <summary>Lê um .jsonl que outro processo vai acrescentando: só linhas completas, a partir de onde parou.</summary>
public sealed class JsonlTail<T>(string path)
{
    private long offset;
    private string carry = "";

    public string Path { get; } = path;

    public List<T> ReadNew()
    {
        var items = new List<T>();
        if (!File.Exists(Path))
        {
            return items;
        }
        using var fs = new FileStream(Path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete);
        if (fs.Length < offset)
        {
            offset = 0;
            carry = "";
        }
        fs.Seek(offset, SeekOrigin.Begin);
        using var reader = new StreamReader(fs, Encoding.UTF8);
        var text = carry + reader.ReadToEnd();
        offset = fs.Length;
        var lines = text.Split('\n');
        carry = lines[^1];
        foreach (var line in lines[..^1])
        {
            if (line.Trim().Length > 0 && JsonSerializer.Deserialize<T>(line) is { } item)
            {
                items.Add(item);
            }
        }
        return items;
    }
}

public static class RunFiles
{
    public static string RunsDir(string dataHome) => Path.Combine(dataHome, "runs");

    /// <summary>Treino mais recente de um jogo (pasta `runs/&lt;jogo&gt;-&lt;tag&gt;` com meta.json do mesmo jogo).</summary>
    public static string? LatestRun(string dataHome, string gameId)
    {
        var runs = RunsDir(dataHome);
        if (!Directory.Exists(runs))
        {
            return null;
        }
        return Directory.GetDirectories(runs, gameId + "-*")
            .Select(d => (Dir: d, Meta: Path.Combine(d, "meta.json")))
            .Where(x => File.Exists(x.Meta) && ReadJson<RunMeta>(x.Meta)?.Game == gameId)
            .OrderByDescending(x => File.GetLastWriteTimeUtc(x.Meta))
            .Select(x => x.Dir)
            .FirstOrDefault();
    }

    public static T? ReadJson<T>(string path) where T : class
    {
        if (!File.Exists(path))
        {
            return null;
        }
        try
        {
            using var fs = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete);
            return JsonSerializer.Deserialize<T>(fs);
        }
        catch (Exception ex) when (ex is IOException or JsonException)
        {
            return null;
        }
    }
}
