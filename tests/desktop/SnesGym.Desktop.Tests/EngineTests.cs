using System.Text.Json.Nodes;
using SnesGym.Desktop.Engine;
using SnesGym.Desktop.ViewModels;

namespace SnesGym.Desktop.Tests;

public sealed class EngineTests
{
    [Fact]
    public void Doctor_report_marks_cpu_only_torch_and_blocked_emuhawk()
    {
        const string json = """
            {"snes_gym":"0.2.0","python":"3.12.10","gpu":"RTX 4090","torch":"2.14.1 cuda=não",
             "emuhawk":"BLOCKED: EmuHawk não configurado","games":"1 (0 prontos para treinar)"}
            """;

        var checks = DoctorReport.Parse(json);

        Assert.Equal(CheckState.Attention, checks.Single(c => c.Label == "PyTorch").State);
        Assert.True(checks.Single(c => c.Label == "EmuHawk").IsBlocked);
        Assert.True(checks.Single(c => c.Label == "Jogos").IsOk);
    }

    [Fact]
    public void Worker_message_parses_frame_with_signals_and_rejects_other_protocol_version()
    {
        var msg = WorkerMessage.Parse("""
            {"v":2,"type":"frame","emu_frame":12,"rtt_ms_p50":20.5,"net_shape":[4,72,96],"viewport":[0,0,1,0.5],
             "signals":{"x":121.0},"signal_error":null}
            """);

        Assert.Equal("frame", msg.Type);
        Assert.Equal(12, msg.EmuFrame);
        Assert.Equal(121.0, msg.Signals!["x"]);
        Assert.Equal([0, 0, 1, 0.5], msg.Viewport!);
        Assert.Throws<FormatException>(() => WorkerMessage.Parse("""{"v":1,"type":"frame"}"""));
    }

    [Fact]
    public void Cli_result_reason_prefers_engine_json_over_stderr()
    {
        Assert.Equal("ROM não encontrada", new CliResult(1, """{"status":"FAIL","reason":"ROM não encontrada"}""", "trace").Reason());
        Assert.Equal("última", new CliResult(1, "não é json", "primeira\núltima\n").Reason());
    }

    [Fact]
    public void Jsonl_tail_returns_only_complete_new_lines()
    {
        var file = Path.GetTempFileName();
        try
        {
            File.WriteAllText(file, "{\"episode\":0,\"progress\":1}\n{\"episode\":1,");
            var tail = new JsonlTail<EpisodeRecord>(file);
            Assert.Single(tail.ReadNew());
            File.AppendAllText(file, "\"progress\":2}\n");
            var next = tail.ReadNew();
            Assert.Single(next);
            Assert.Equal(2, next[0].Progress);
            Assert.Empty(tail.ReadNew());
        }
        finally
        {
            File.Delete(file);
        }
    }

    [Fact]
    public void Latest_run_is_the_newest_of_the_same_game_only()
    {
        var home = Directory.CreateTempSubdirectory("sg-runs").FullName;
        try
        {
            var old = TelemetryFixture.WriteRun(home, 2, "demo-a");
            File.SetLastWriteTimeUtc(Path.Combine(old, "meta.json"), DateTime.UtcNow.AddHours(-1));
            var newest = TelemetryFixture.WriteRun(home, 2, "demo-b");
            Directory.CreateDirectory(Path.Combine(home, "runs", "demox-c"));

            Assert.Equal(newest, RunFiles.LatestRun(home, "demo"));
            Assert.Null(RunFiles.LatestRun(home, "smk"));
        }
        finally
        {
            Directory.Delete(home, recursive: true);
        }
    }

    [Fact]
    public void Game_list_reads_names_and_falls_back_to_folder_for_broken_json()
    {
        var home = Directory.CreateTempSubdirectory("sg-list").FullName;
        try
        {
            TelemetryFixture.WriteGame(home);
            var broken = Directory.CreateDirectory(Path.Combine(home, "games", "zz")).FullName;
            File.WriteAllText(Path.Combine(broken, "game.json"), "{ quebrado");

            var games = GameDocument.List(home);

            Assert.Equal(["Jogo Demo", "zz"], games.Select(g => g.Name));
            Assert.Equal("demo", games[0].Id);
        }
        finally
        {
            Directory.Delete(home, recursive: true);
        }
    }

    [Fact]
    public void Game_document_save_keeps_fields_the_app_does_not_edit()
    {
        var home = Directory.CreateTempSubdirectory("sg-doc").FullName;
        try
        {
            var path = TelemetryFixture.WriteGame(home);
            var doc = GameDocument.Load(path);
            doc.Root["name"] = "Outro";
            doc.Save();

            var again = GameDocument.Load(path);
            Assert.Equal("Outro", GameDocument.Text(again.Root, "name"));
            Assert.Equal("abc123", GameDocument.Text(again.Root, "rom_sha1"));
            Assert.Equal("vs.State", GameDocument.Text(again.Root["versus"], "state"));
            Assert.Equal(["largada.State", "outra.State"], again.StateFiles());
            Assert.False(File.Exists(path + ".tmp"));
        }
        finally
        {
            Directory.Delete(home, recursive: true);
        }
    }

    [Fact]
    public void Reward_item_writes_only_fields_of_its_kind()
    {
        var item = new RewardItem(JsonNode.Parse("""{"id":"b","kind":"delta","value":"bananas","clip":"gain","weight":0.5,"custom":1}""")!.AsObject());

        item.Kind = "milestone";
        item.Every = 500;
        item.Enabled = false;
        var json = item.ToJson();

        Assert.Equal(500, GameDocument.Number(json, "every"));
        Assert.False(json.ContainsKey("value"));
        Assert.False(json.ContainsKey("clip"));
        Assert.False(GameDocument.Flag(json, "enabled", true));
        Assert.Equal(1, GameDocument.Number(json, "custom"));
    }

    [Fact]
    public void Signal_item_with_expression_drops_memory_fields_and_numeric_address_shows_as_hex()
    {
        var memory = new SignalItem(JsonNode.Parse("""{"name":"lives","address":1397,"kind":"u8"}""")!.AsObject());
        Assert.Equal("0x0575", memory.Address);

        memory.Expr = "lives * 2";
        var json = memory.ToJson();

        Assert.False(json.ContainsKey("address"));
        Assert.Equal("lives * 2", GameDocument.Text(json, "expr"));
    }

    [Fact]
    public void Action_item_writes_pressed_buttons_in_snes_order()
    {
        var action = new ActionItem(JsonNode.Parse("""{"name":"correr","buttons":["Y","Right"]}""")!.AsObject());

        action.Buttons.Single(b => b.Name == "B").On = true;

        Assert.Equal("""["Right","B","Y"]""", action.ToJson()["buttons"]!.ToJsonString());
    }

    [Fact]
    public void Locator_reports_missing_python_environment_instead_of_throwing()
    {
        var root = Directory.CreateTempSubdirectory("sg-locator").FullName;
        try
        {
            File.WriteAllText(Path.Combine(root, "pyproject.toml"), "[project]\nname = \"snes-gym\"\n");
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

    [Theory]
    [InlineData(null, false, "houver um Rival")]
    [InlineData("""{"version":1,"metrics":{"finished":false,"progress":318}}""", false, "chegar a 2.000 pixels; hoje o v1 chega a 318")]
    [InlineData("""{"version":2,"metrics":{"finished":false,"progress":2000}}""", true, "chega a 2.000 pixels")]
    [InlineData("""{"version":4,"metrics":{"finished":true,"progress":5}}""", true, "termina a largada")]
    [InlineData("""{"version":8,"metrics":{"finished":false,"progress":845,"levels":1}}""", true, "passa 1 fase")]
    public void Live_opens_only_when_the_rival_plays_the_minimum(string? champion, bool ready, string text)
    {
        var (isReady, message) = WatchViewModel.LiveReadiness(champion is null ? null : JsonNode.Parse(champion), 2000, "pixels");

        Assert.Equal(ready, isReady);
        Assert.Contains(text, message);
    }

    [Theory]
    [InlineData(@"C:\dados\runs\dkc-live1\checkpoints\model_250000_steps.zip", "o treino live1 em 250.000 passos")]
    [InlineData(@"C:\dados\games\dkc\rival\champion.zip", "o Rival")]
    public void Watch_names_the_model_it_follows(string path, string label)
    {
        Assert.Equal(label, WatchViewModel.ModelLabel(path, "dkc"));
    }
}
