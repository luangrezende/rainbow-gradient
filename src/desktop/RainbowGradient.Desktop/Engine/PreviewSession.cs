using System.Diagnostics;
using System.Text.Json;
using System.Text.Json.Serialization;

namespace RainbowGradient.Desktop.Engine;

/// <summary>Mensagem do worker `rainbow-gradient preview` (protocolo v1, uma por linha).</summary>
public sealed record PreviewMessage
{
    public const int SupportedVersion = 1;

    [JsonPropertyName("v")] public int Version { get; init; }
    [JsonPropertyName("type")] public string Type { get; init; } = "";
    [JsonPropertyName("mode")] public string? Mode { get; init; }
    [JsonPropertyName("message")] public string? Message { get; init; }
    [JsonPropertyName("emu_frame")] public long EmuFrame { get; init; }
    [JsonPropertyName("lagged")] public bool Lagged { get; init; }
    [JsonPropertyName("rtt_ms_p50")] public double RttP50 { get; init; }
    [JsonPropertyName("rtt_ms_p95")] public double RttP95 { get; init; }
    [JsonPropertyName("raw_size")] public int[]? RawSize { get; init; }
    [JsonPropertyName("raw_png")] public string? RawPng { get; init; }
    [JsonPropertyName("net_shape")] public int[]? NetShape { get; init; }
    [JsonPropertyName("net_png")] public string? NetPng { get; init; }
    [JsonPropertyName("steps")] public long Steps { get; init; }
    [JsonPropertyName("system_id")] public string? SystemId { get; init; }
    [JsonPropertyName("player")] public int Player { get; init; }
    [JsonPropertyName("policy")] public DecisionSnapshot? Policy { get; init; }
    [JsonPropertyName("done")] public bool Done { get; init; }
    [JsonPropertyName("outcome")] public string? Outcome { get; init; }

    public static PreviewMessage Parse(string line)
    {
        var msg = JsonSerializer.Deserialize<PreviewMessage>(line)
                  ?? throw new FormatException("linha vazia do worker");
        if (msg.Version != SupportedVersion)
        {
            throw new FormatException($"protocolo do worker v{msg.Version}, o app entende v{SupportedVersion}");
        }
        return msg;
    }
}

/// <summary>Um worker de prévia. Para pelo stdin; se não sair a tempo, mata a árvore (o EmuHawk sai junto pelo Job Object).</summary>
public sealed class PreviewSession : IAsyncDisposable
{
    private readonly Process process;
    private readonly Task pump;
    private readonly Queue<string> stderrTail = new();

    private PreviewSession(Process process, Func<PreviewMessage, Task> onMessage, Action<string> onFault)
    {
        this.process = process;
        process.ErrorDataReceived += (_, e) =>
        {
            if (e.Data is null)
            {
                return;
            }
            lock (stderrTail)
            {
                stderrTail.Enqueue(e.Data);
                while (stderrTail.Count > 20)
                {
                    stderrTail.Dequeue();
                }
            }
        };
        process.BeginErrorReadLine();
        pump = Task.Run(() => PumpAsync(onMessage, onFault));
    }

    private string LastStderrLine()
    {
        lock (stderrTail)
        {
            return stderrTail.LastOrDefault(l => l.Trim().Length > 0) ?? "";
        }
    }

    public static PreviewSession Start(EngineInfo engine, IEnumerable<string> workerArgs, Func<PreviewMessage, Task> onMessage,
        Action<string> onFault)
    {
        if (!engine.IsReady)
        {
            throw new InvalidOperationException(engine.Problem);
        }
        var psi = EngineProcess.StartInfo(engine, workerArgs);
        var process = Process.Start(psi) ?? throw new InvalidOperationException("O worker não abriu.");
        return new PreviewSession(process, onMessage, onFault);
    }

    private async Task PumpAsync(Func<PreviewMessage, Task> onMessage, Action<string> onFault)
    {
        try
        {
            while (await process.StandardOutput.ReadLineAsync() is { } line)
            {
                if (line.Length == 0)
                {
                    continue;
                }
                await onMessage(PreviewMessage.Parse(line));
            }
            await process.WaitForExitAsync();
            if (process.ExitCode is not (0 or -1))
            {
                onFault($"worker saiu com {process.ExitCode}. {LastStderrLine()}");
            }
        }
        catch (Exception ex) when (ex is FormatException or JsonException or InvalidOperationException or IOException)
        {
            onFault(ex.Message);
        }
    }

    public async Task StopAsync()
    {
        if (!process.HasExited)
        {
            try
            {
                await process.StandardInput.WriteLineAsync("stop");
                await process.StandardInput.FlushAsync();
                process.StandardInput.Close();
            }
            catch (IOException)
            {
                // o worker já fechou o stdin
            }
            using var grace = new CancellationTokenSource(TimeSpan.FromSeconds(15));
            try
            {
                await process.WaitForExitAsync(grace.Token);
            }
            catch (OperationCanceledException)
            {
                process.Kill(entireProcessTree: true);
            }
        }
        await pump;
    }

    public async ValueTask DisposeAsync()
    {
        await StopAsync();
        process.Dispose();
    }
}
