using System.Text.Json;

namespace RainbowGradient.Desktop.Tests;

/// <summary>Telemetria sintética no formato do motor (v1), só para testar leitura e tela.</summary>
internal static class TelemetryFixture
{
    // PNG 32x12 cinza gerado pelo OpenCV.
    private const string TinyPng =
        "iVBORw0KGgoAAAANSUhEUgAAACAAAAAMCAAAAAAmf+BlAAAAJ0lEQVQYGX3BAQEAAACCIH3t/B4Exmd8xmd8xmd8xmd8xmd8xmd8A7zGBa0RKLhEAAAAAElFTkSuQmCC";

    public static string Write(string home, int episodes, string name = "smk-ppo-fixture", string? resumedFrom = null)
    {
        var run = Directory.CreateDirectory(Path.Combine(home, "runs", name)).FullName;
        var labels = new[] { "esq acelera", "esq solta", "esq freia", "reto acelera", "reto solta", "reto freia",
            "dir acelera", "dir solta", "dir freia" };
        File.WriteAllText(Path.Combine(run, "meta.json"), JsonSerializer.Serialize(new
        {
            v = 1, run = "fixture", game = "Super Mario Kart (SNES)", track = "Mario Circuit 1", method = "PPO",
            minutes_budget = 30, checkpoints_per_lap = 30, actions = labels, resumed_from = resumedFrom,
            baselines = new Dictionary<string, double> { ["accelerate"] = 3, ["random"] = 0 },
            reward_weights = new Dictionary<string, double> { ["progress"] = 100, ["offroad"] = -0.3, ["offroad_progress"] = 0 },
        }));
        using (var w = new StreamWriter(Path.Combine(run, "episodes.jsonl")))
        {
            for (var i = 0; i < episodes; i++)
            {
                w.WriteLine(JsonSerializer.Serialize(new
                {
                    v = 1, episode = i, timesteps = i * 200, reward = i * 0.5 - 7, steps = 200,
                    checkpoints = Math.Min(24, i / 3.0), laps = 0, outcome = "timeout",
                    terms = new Dictionary<string, double> { ["progress"] = i * 0.3, ["time"] = -2 },
                    offroad_steps = Math.Max(0, 120 - i * 2),
                }));
            }
        }
        File.WriteAllText(Path.Combine(run, "updates.jsonl"),
            JsonSerializer.Serialize(new { v = 1, timesteps = 1024, entropy_loss = -2.1, value_loss = 0.05, approx_kl = 0.003 }) + "\n" +
            JsonSerializer.Serialize(new { v = 1, timesteps = 2048, entropy_loss = -1.8, value_loss = 0.04, approx_kl = 0.004 }) + "\n");
        File.WriteAllText(Path.Combine(run, "live.json"), JsonSerializer.Serialize(new
        {
            v = 1, kind = "train", timesteps = 12000, steps_per_s = 104.0, net_png = TinyPng, episode = 60, step = 40,
            action = 3, action_label = "reto acelera", buttons = new[] { "B" },
            probs = labels.Select((l, i) => new { label = l, p = i == 3 ? 0.6 : 0.05 }).ToArray(),
            value = 4.2, reward_terms = new Dictionary<string, double> { ["progress"] = 0.4, ["time"] = -0.01 },
            episode_terms = new Dictionary<string, double> { ["progress"] = 6.1, ["time"] = -0.4, ["stall"] = -0.2 },
            checkpoints = 7.0, laps = 0, flags = Array.Empty<string>(),
        }));
        return run;
    }
}
