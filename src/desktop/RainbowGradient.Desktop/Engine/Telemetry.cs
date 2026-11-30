using System.Text;
using System.Text.Json;
using System.Text.Json.Serialization;

namespace RainbowGradient.Desktop.Engine;

/// <summary>Decisão da policy num passo (mesmo formato no live.json do treino e no worker smk watch).</summary>
public sealed record DecisionSnapshot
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
    [JsonPropertyName("checkpoints")] public double Checkpoints { get; init; }
    [JsonPropertyName("laps")] public int Laps { get; init; }
    [JsonPropertyName("flags")] public string[] Flags { get; init; } = [];
}

public sealed record ActionProbability([property: JsonPropertyName("label")] string Label, [property: JsonPropertyName("p")] double P);

/// <summary>live.json do treino: a decisão vem achatada junto com o progresso do run.</summary>
public sealed record LiveTraining
{
    [JsonPropertyName("v")] public int Version { get; init; }
    [JsonPropertyName("timesteps")] public long Timesteps { get; init; }
    [JsonPropertyName("steps_per_s")] public double StepsPerSecond { get; init; }
    [JsonPropertyName("net_png")] public string? NetPng { get; init; }
    [JsonPropertyName("episode")] public int Episode { get; init; }
    [JsonPropertyName("step")] public int Step { get; init; }
    [JsonPropertyName("action")] public int Action { get; init; }
    [JsonPropertyName("action_label")] public string ActionLabel { get; init; } = "";
    [JsonPropertyName("buttons")] public string[] Buttons { get; init; } = [];
    [JsonPropertyName("probs")] public ActionProbability[] Probs { get; init; } = [];
    [JsonPropertyName("value")] public double Value { get; init; }
    [JsonPropertyName("reward_terms")] public Dictionary<string, double> RewardTerms { get; init; } = [];
    [JsonPropertyName("episode_terms")] public Dictionary<string, double> EpisodeTerms { get; init; } = [];
    [JsonPropertyName("checkpoints")] public double Checkpoints { get; init; }
    [JsonPropertyName("laps")] public int Laps { get; init; }
    [JsonPropertyName("flags")] public string[] Flags { get; init; } = [];

    public DecisionSnapshot Decision => new()
    {
        Episode = Episode, Step = Step, Action = Action, ActionLabel = ActionLabel, Buttons = Buttons, Probs = Probs,
        Value = Value, RewardTerms = RewardTerms, EpisodeTerms = EpisodeTerms, Checkpoints = Checkpoints, Laps = Laps,
        Flags = Flags,
    };
}

public sealed record EpisodeRecord
{
    [JsonPropertyName("episode")] public int Episode { get; init; }
    [JsonPropertyName("timesteps")] public long Timesteps { get; init; }
    [JsonPropertyName("reward")] public double Reward { get; init; }
    [JsonPropertyName("steps")] public int Steps { get; init; }
    [JsonPropertyName("checkpoints")] public double Checkpoints { get; init; }
    [JsonPropertyName("laps")] public int Laps { get; init; }
    [JsonPropertyName("outcome")] public string Outcome { get; init; } = "";
    [JsonPropertyName("terms")] public Dictionary<string, double> Terms { get; init; } = [];
}

public sealed record UpdateRecord
{
    [JsonPropertyName("timesteps")] public long Timesteps { get; init; }
    [JsonPropertyName("entropy_loss")] public double EntropyLoss { get; init; }
    [JsonPropertyName("value_loss")] public double ValueLoss { get; init; }
    [JsonPropertyName("approx_kl")] public double ApproxKl { get; init; }
    [JsonPropertyName("explained_variance")] public double ExplainedVariance { get; init; }
}

public sealed record RunEnd
{
    [JsonPropertyName("timesteps")] public long Timesteps { get; init; }
    [JsonPropertyName("minutes")] public double Minutes { get; init; }
    [JsonPropertyName("stopped_by_user")] public bool StoppedByUser { get; init; }
    [JsonPropertyName("error")] public string? Error { get; init; }
}

public sealed record RunMeta
{
    [JsonPropertyName("run")] public string Run { get; init; } = "";
    [JsonPropertyName("game")] public string Game { get; init; } = "";
    [JsonPropertyName("track")] public string Track { get; init; } = "";
    [JsonPropertyName("method")] public string Method { get; init; } = "";
    [JsonPropertyName("minutes_budget")] public double MinutesBudget { get; init; }
    [JsonPropertyName("resumed_from")] public string? ResumedFrom { get; init; }
    [JsonPropertyName("checkpoints_per_lap")] public int CheckpointsPerLap { get; init; } = 30;
    [JsonPropertyName("baselines")] public Dictionary<string, double> Baselines { get; init; } = [];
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
            if (line.Trim().Length == 0)
            {
                continue;
            }
            if (JsonSerializer.Deserialize<T>(line) is { } item)
            {
                items.Add(item);
            }
        }
        return items;
    }
}

public static class RunFiles
{
    public static string DataHome() =>
        Environment.GetEnvironmentVariable("RAINBOW_GRADIENT_HOME") is { Length: > 0 } home
            ? home
            : System.IO.Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "RainbowGradient");

    public static string? LatestRun(string dataHome)
    {
        var runs = System.IO.Path.Combine(dataHome, "runs");
        if (!Directory.Exists(runs))
        {
            return null;
        }
        return Directory.GetDirectories(runs)
            .Where(d => File.Exists(System.IO.Path.Combine(d, "meta.json")))
            .OrderByDescending(d => File.GetLastWriteTimeUtc(System.IO.Path.Combine(d, "meta.json")))
            .FirstOrDefault();
    }

    public static string? LatestModel(string dataHome)
    {
        var runs = System.IO.Path.Combine(dataHome, "runs");
        if (!Directory.Exists(runs))
        {
            return null;
        }
        // O mais treinado, não o mais recente: um smoke de 1 minuto não pode virar "a IA".
        return Directory.GetDirectories(runs)
            .Where(d => File.Exists(System.IO.Path.Combine(d, "model.zip")))
            .Select(d => (Dir: d, Steps: ReadJson<RunReport>(System.IO.Path.Combine(d, "report.json"))?.Timesteps ?? 0))
            .OrderByDescending(x => x.Steps)
            .Select(x => System.IO.Path.Combine(x.Dir, "model.zip"))
            .FirstOrDefault();
    }

    private sealed record RunReport([property: JsonPropertyName("timesteps")] long Timesteps);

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
