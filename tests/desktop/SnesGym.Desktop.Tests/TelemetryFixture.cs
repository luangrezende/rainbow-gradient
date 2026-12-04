using System.Text.Json;

namespace SnesGym.Desktop.Tests;

/// <summary>Jogo e telemetria sintéticos no formato do motor (v2), só para testar leitura e tela.</summary>
internal static class TelemetryFixture
{
    // PNG 32x12 cinza gerado pelo OpenCV.
    public const string TinyPng =
        "iVBORw0KGgoAAAANSUhEUgAAACAAAAAMCAAAAAAmf+BlAAAAJ0lEQVQYGX3BAQEAAACCIH3t/B4Exmd8xmd8xmd8xmd8xmd8xmd8A7zGBa0RKLhEAAAAAElFTkSuQmCC";

    public static readonly string[] Labels = ["nada", "direita", "correr", "pular"];

    public const string GameJson = """
        {
          "format": 1,
          "id": "demo",
          "name": "Jogo Demo",
          "rom": "C:/roms/demo.sfc",
          "rom_sha1": "abc123",
          "notes": "campo que o app não edita",
          "viewport": [0, 0, 1, 0.5],
          "perception": { "width": 96, "height": 48, "grayscale": true, "stack": 4 },
          "actions": [
            { "name": "nada", "buttons": [] },
            { "name": "direita", "buttons": ["Right"] },
            { "name": "correr", "buttons": ["Right", "Y"] },
            { "name": "pular", "buttons": ["B"] }
          ],
          "signals": [
            { "name": "x", "address": "0x088B", "kind": "u16le", "domain": "WRAM" },
            { "name": "lives", "address": 1397, "kind": "u8" },
            { "name": "half", "expr": "x / 2" }
          ],
          "progress": { "value": "x", "label": "pixels", "max_jump": 64, "stuck_steps": 200 },
          "rewards": [
            { "id": "progress", "label": "Avanço", "kind": "progress", "weight": 0.1 },
            { "id": "bananas", "label": "Bananas", "kind": "delta", "value": "bananas", "clip": "gain", "weight": 0.5 },
            { "id": "stall", "label": "Parado", "kind": "stall", "steps": 60, "weight": -0.05, "enabled": false },
            { "id": "death", "label": "Morte", "kind": "end", "outcome": "failed", "weight": -20 }
          ],
          "end": [{ "when": "lives < 5", "outcome": "failed" }],
          "start_states": ["largada.State"],
          "evaluation": { "episodes": 3, "max_steps": 3000 },
          "versus": { "state": "vs.State", "player": 2 }
        }
        """;

    public static string WriteGame(string home)
    {
        var dir = Directory.CreateDirectory(Path.Combine(home, "games", "demo")).FullName;
        Directory.CreateDirectory(Path.Combine(dir, "states"));
        File.WriteAllText(Path.Combine(dir, "states", "largada.State"), "x");
        File.WriteAllText(Path.Combine(dir, "states", "outra.State"), "x");
        var path = Path.Combine(dir, "game.json");
        File.WriteAllText(path, GameJson);
        return path;
    }

    public static string WriteRun(string home, int episodes, string name = "demo-fixture")
    {
        var run = Directory.CreateDirectory(Path.Combine(home, "runs", name)).FullName;
        File.WriteAllText(Path.Combine(run, "meta.json"), JsonSerializer.Serialize(new
        {
            v = 2, run = "fixture", game = "demo", game_name = "Jogo Demo", method = "PPO", minutes_budget = 30,
            actions = Labels, progress_label = "pixels",
            rewards = new Dictionary<string, object>
            {
                ["progress"] = new { label = "Avanço", weight = 0.1, enabled = true },
                ["time"] = new { label = "Tempo", weight = -0.01, enabled = true },
                ["death"] = new { label = "Morte", weight = -20, enabled = true },
            },
        }));
        using (var w = new StreamWriter(Path.Combine(run, "episodes.jsonl")))
        {
            for (var i = 0; i < episodes; i++)
            {
                w.WriteLine(JsonSerializer.Serialize(new
                {
                    v = 2, episode = i, timesteps = i * 200, reward = i * 0.5 - 7, steps = 200, progress = 100.0 + i * 10,
                    outcome = i % 3 == 0 ? "finished" : "failed",
                    terms = new Dictionary<string, double> { ["progress"] = i * 0.3, ["time"] = -2, ["death"] = -20 },
                    term_steps = new Dictionary<string, int> { ["time"] = 200 }, reward_revision = 0,
                }));
            }
        }
        File.WriteAllText(Path.Combine(run, "updates.jsonl"),
            JsonSerializer.Serialize(new { v = 2, timesteps = 1024, entropy_loss = -2.1, value_loss = 0.05, approx_kl = 0.003 }) + "\n" +
            JsonSerializer.Serialize(new { v = 2, timesteps = 2048, entropy_loss = -1.8, value_loss = 0.04, approx_kl = 0.004 }) + "\n");
        File.WriteAllText(Path.Combine(run, "reward-changes.jsonl"),
            JsonSerializer.Serialize(new { v = 2, revision = 1, timesteps = 2049 }) + "\n");
        File.WriteAllText(Path.Combine(run, "live.json"), JsonSerializer.Serialize(new
        {
            v = 2, timesteps = 12000, steps_per_s = 98.7, net_png = TinyPng, raw_png = TinyPng, viewport = new[] { 0, 0, 1, 0.5 },
            reward_revision = 1, reward_error = (string?)null, episode = 60, step = 40, action = 2, action_label = "correr",
            buttons = new[] { "Right", "Y" },
            probs = Labels.Select((l, i) => new { label = l, p = i == 2 ? 0.7 : 0.1 }).ToArray(),
            value = 4.2, reward_terms = new Dictionary<string, double> { ["progress"] = 0.4, ["time"] = -0.01 },
            episode_terms = new Dictionary<string, double> { ["progress"] = 6.1, ["time"] = -0.4 },
            progress = 712.0, signals = new Dictionary<string, double> { ["x"] = 790, ["lives"] = 5 },
            active = new[] { "time" }, flags = new[] { "discontinuity" }, emu_frame = 3887,
        }));
        return run;
    }
}
