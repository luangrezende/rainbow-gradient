using System.Text.Json;
using RainbowGradient.Desktop.Engine;

namespace RainbowGradient.Desktop.Tests;

public sealed class EngineTests
{
    [Fact]
    public void Pending_parser_reads_only_open_items_with_priority()
    {
        const string md = """
            # Pendências

            ## Abertas

            ### PEND-001 — Falta ROM
            - Prioridade: P1
            - Local: x

            ### PEND-004 — EmuHawk pode travar
            - Prioridade: P2

            ## Resolvidas

            ### PEND-002 — Torch instalado
            - Prioridade: P2
            """;

        var items = PendingItems.ParseOpen(md.Replace("\n", "\r\n", StringComparison.Ordinal));

        Assert.Equal([new PendingItem("PEND-001", "Falta ROM", "P1"), new PendingItem("PEND-004", "EmuHawk pode travar", "P2")], items);
    }

    [Fact]
    public void Doctor_report_marks_blocked_rom_and_cpu_only_torch()
    {
        const string json = """
            {"rainbow-gradient":"0.1.0","python":"3.12.10","gpu":"RTX 4090","torch":"2.14.1 cuda=não",
             "emuhawk":"C:/x/EmuHawk.exe","rom":"BLOCKED: não configurada","integração":"BLOCKED"}
            """;

        var report = DoctorReport.Parse(json);

        Assert.True(report.IntegrationBlocked);
        Assert.Equal(CheckState.Blocked, report.Checks.Single(c => c.Label == "ROM do jogo").State);
        Assert.Equal(CheckState.Attention, report.Checks.Single(c => c.Label == "PyTorch").State);
        Assert.Equal(CheckState.Ok, report.Checks.Single(c => c.Label == "EmuHawk").State);
    }

    [Fact]
    public void Preview_message_parses_frame_and_rejects_other_protocol_version()
    {
        var msg = PreviewMessage.Parse("""{"v":1,"type":"frame","mode":"null-emulator","emu_frame":12,"rtt_ms_p50":20.5,"net_shape":[4,72,96]}""");

        Assert.Equal("frame", msg.Type);
        Assert.Equal(12, msg.EmuFrame);
        Assert.Equal([4, 72, 96], msg.NetShape!);
        Assert.Throws<FormatException>(() => PreviewMessage.Parse("""{"v":2,"type":"frame"}"""));
    }

    [Fact]
    public void Nav_item_exposes_only_its_title_as_accessible_name()
    {
        var item = new RainbowGradient.Desktop.ViewModels.NavItem("Visão e decisões", new Avalonia.Media.StreamGeometry(),
            new RainbowGradient.Desktop.ViewModels.OverviewViewModel(new EngineInfo(null, null, "x")));

        Assert.Equal("Visão e decisões", item.ToString());
    }

    [Fact]
    public void Training_summary_reads_latest_run_and_matching_eval_and_baselines()
    {
        var data = Directory.CreateTempSubdirectory("rg-runs").FullName;
        try
        {
            var run = Directory.CreateDirectory(Path.Combine(data, "runs", "smk-ppo-a")).FullName;
            File.WriteAllText(Path.Combine(run, "report.json"),
                """{"run":"a","timesteps":1000,"minutes":2.5,"steps_per_s":100.0,"episodes":7}""");
            var reports = Directory.CreateDirectory(Path.Combine(data, "reports")).FullName;
            File.WriteAllText(Path.Combine(reports, "smk-eval-1.json"),
                $$"""{"model":{{JsonSerializer.Serialize(Path.Combine(run, "model.zip"))}},"checkpoints_median":9.0}""");
            File.WriteAllText(Path.Combine(reports, "smk-baseline-accelerate-1.json"), """{"checkpoints_median":3.0}""");

            var s = TrainingRuns.Latest(data);

            Assert.NotNull(s);
            Assert.Equal(1000, s.Timesteps);
            Assert.Equal(9.0, s.EvalCheckpoints);
            Assert.Equal(3.0, s.BaselineAccelerate);
            Assert.Null(s.BaselineRandom);
            Assert.Null(TrainingRuns.Latest(Path.Combine(data, "nada")));
        }
        finally
        {
            Directory.Delete(data, recursive: true);
        }
    }

    [Fact]
    public void Champion_is_read_and_becomes_the_model_to_watch_and_continue()
    {
        var home = Directory.CreateTempSubdirectory("rg-champ").FullName;
        try
        {
            Assert.Null(RunFiles.Champion(home));
            var rivals = Directory.CreateDirectory(Path.Combine(home, "rivals", "smk-mc1")).FullName;
            File.WriteAllText(Path.Combine(rivals, "champion.zip"), "x");
            File.WriteAllText(Path.Combine(rivals, "champion.json"), """
                {"name":"Rival","version":3,"source":"run-x/model.zip",
                 "metrics_view":{"finished":true,"laps":5,"checkpoints":152,"race_seconds":67.5,"sand_percent":10.7}}
                """);

            var champ = RunFiles.Champion(home);

            Assert.NotNull(champ);
            Assert.Equal("Rival v3", champ.Headline);
            Assert.Contains("5 voltas em 67,5 s", champ.Detail);
            Assert.Equal(RunFiles.ChampionModel(home), RunFiles.LatestModel(home));
        }
        finally
        {
            Directory.Delete(home, recursive: true);
        }
    }

    [Fact]
    public void Run_continued_from_champion_traces_back_to_the_version_in_force_when_it_started()
    {
        var home = Directory.CreateTempSubdirectory("rg-chain").FullName;
        try
        {
            var runs = Path.Combine(home, "runs");
            var v1 = Directory.CreateDirectory(Path.Combine(runs, "smk-ppo-a")).FullName;
            var v2 = Directory.CreateDirectory(Path.Combine(runs, "smk-ppo-b")).FullName;
            var rivals = Directory.CreateDirectory(Path.Combine(home, "rivals", "smk-mc1")).FullName;
            File.WriteAllText(Path.Combine(rivals, "champion.zip"), "x");
            File.WriteAllText(Path.Combine(rivals, "champion.json"), """
                {"name":"Rival","version":2,"source":"smk-ppo-b/model.zip","metrics_view":{},
                 "history":[{"source":"smk-ppo-a","promoted_at":100},{"source":"b/model.zip","promoted_at":200}]}
                """);
            var champion = RunFiles.ChampionModel(home);

            Assert.Equal(v1, RunFiles.SourceRunDir(home, champion, startedAt: 150));
            Assert.Equal(v2, RunFiles.SourceRunDir(home, champion, startedAt: 250));
            Assert.Null(RunFiles.SourceRunDir(home, champion, startedAt: 50));
            Assert.Equal(v1, RunFiles.SourceRunDir(home, Path.Combine(v1, "checkpoints", "model_50000_steps.zip"), 0));
        }
        finally
        {
            Directory.Delete(home, recursive: true);
        }
    }

    [Fact]
    public void Jsonl_tail_returns_only_complete_new_lines()
    {
        var file = Path.GetTempFileName();
        try
        {
            File.WriteAllText(file, "{\"episode\":0,\"checkpoints\":1}\n{\"episode\":1,");
            var tail = new JsonlTail<EpisodeRecord>(file);
            Assert.Single(tail.ReadNew());
            File.AppendAllText(file, "\"checkpoints\":2}\n");
            var next = tail.ReadNew();
            Assert.Single(next);
            Assert.Equal(2, next[0].Checkpoints);
            Assert.Empty(tail.ReadNew());
        }
        finally
        {
            File.Delete(file);
        }
    }

    [Fact]
    public void Locator_reports_missing_python_environment_instead_of_throwing()
    {
        var root = Directory.CreateTempSubdirectory("rg-locator").FullName;
        try
        {
            File.WriteAllText(Path.Combine(root, "pyproject.toml"), "[project]\nname = \"rainbow-gradient\"\n");
            var nested = Directory.CreateDirectory(Path.Combine(root, "artifacts", "app")).FullName;

            var info = EngineLocator.Find(nested);

            Assert.Equal(root, info.RepoRoot);
            Assert.False(info.IsReady);
            Assert.Contains("run.cmd", info.Problem, StringComparison.Ordinal);
        }
        finally
        {
            Directory.Delete(root, recursive: true);
        }
    }
}
