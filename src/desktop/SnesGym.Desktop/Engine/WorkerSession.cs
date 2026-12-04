using System.Diagnostics;
using System.Text.Json;
using System.Text.Json.Serialization;

namespace SnesGym.Desktop.Engine;

/// <summary>Mensagem dos workers `preview`, `watch` e `play` (uma por linha, src/snes_gym/worker.py).</summary>
public sealed record WorkerMessage
{
    public const int SupportedVersion = 2;

    [JsonPropertyName("v")] public int Version { get; init; }
    [JsonPropertyName("type")] public string Type { get; init; } = "";
    [JsonPropertyName("mode")] public string? Mode { get; init; }
    [JsonPropertyName("message")] public string? Message { get; init; }
    [JsonPropertyName("ok")] public bool Ok { get; init; }
    [JsonPropertyName("action")] public string? Action { get; init; }
    [JsonPropertyName("name")] public string? Name { get; init; }
    [JsonPropertyName("emu_frame")] public long EmuFrame { get; init; }
    [JsonPropertyName("rtt_ms_p50")] public double RttP50 { get; init; }
    [JsonPropertyName("rtt_ms_p95")] public double RttP95 { get; init; }
    [JsonPropertyName("raw_png")] public string? RawPng { get; init; }
    [JsonPropertyName("net_shape")] public int[]? NetShape { get; init; }
    [JsonPropertyName("net_png")] public string? NetPng { get; init; }
    [JsonPropertyName("viewport")] public double[]? Viewport { get; init; }
    [JsonPropertyName("steps")] public long Steps { get; init; }
    [JsonPropertyName("signals")] public Dictionary<string, double>? Signals { get; init; }
    [JsonPropertyName("signal_error")] public string? SignalError { get; init; }
    [JsonPropertyName("policy")] public DecisionSnapshot? Policy { get; init; }
    [JsonPropertyName("done")] public bool Done { get; init; }
    [JsonPropertyName("outcome")] public string? Outcome { get; init; }
    [JsonPropertyName("url")] public string? Url { get; init; }
    [JsonPropertyName("model")] public string? Model { get; init; }

    public static WorkerMessage Parse(string line)
    {
        var msg = JsonSerializer.Deserialize<WorkerMessage>(line) ?? throw new FormatException("linha vazia do worker");
        if (msg.Version != SupportedVersion)
        {
            throw new FormatException($"protocolo do worker v{msg.Version}, o app entende v{SupportedVersion}");
        }
        return msg;
    }
}

/// <summary>Um worker do motor. Para pelo stdin; se não sair a tempo, mata a árvore (o EmuHawk sai junto pelo Job Object).</summary>
public sealed class WorkerSession : IAsyncDisposable
{
    private readonly Process process;
    private readonly Task pump;
    private readonly Queue<string> stderrTail = new();

    private WorkerSession(Process process, Func<WorkerMessage, Task> onMessage, Action<string> onFault)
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

    public static WorkerSession Start(EngineInfo engine, IEnumerable<string> args, Func<WorkerMessage, Task> onMessage,
        Action<string> onFault)
    {
        if (!engine.IsReady)
        {
            throw new InvalidOperationException(engine.Problem);
        }
        var process = Process.Start(EngineProcess.Piped(engine, args)) ?? throw new InvalidOperationException("O worker não abriu.");
        return new WorkerSession(process, onMessage, onFault);
    }

    private string LastStderrLine()
    {
        lock (stderrTail)
        {
            return stderrTail.LastOrDefault(l => l.Trim().Length > 0) ?? "";
        }
    }

    private async Task PumpAsync(Func<WorkerMessage, Task> onMessage, Action<string> onFault)
    {
        try
        {
            while (await process.StandardOutput.ReadLineAsync() is { } line)
            {
                if (line.Length > 0)
                {
                    await onMessage(WorkerMessage.Parse(line));
                }
            }
            await process.WaitForExitAsync();
            if (process.ExitCode is not (0 or -1 or CliResult.Blocked))
            {
                onFault($"worker saiu com {process.ExitCode}. {LastStderrLine()}");
            }
        }
        catch (Exception ex) when (ex is FormatException or JsonException or InvalidOperationException or IOException)
        {
            onFault(ex.Message);
        }
    }

    public async Task SendAsync(string command)
    {
        if (process.HasExited)
        {
            return;
        }
        try
        {
            await process.StandardInput.WriteLineAsync(command);
            await process.StandardInput.FlushAsync();
        }
        catch (IOException)
        {
            // o worker já fechou o stdin
        }
    }

    public async Task StopAsync()
    {
        if (!process.HasExited)
        {
            await SendAsync("stop");
            try
            {
                process.StandardInput.Close();
            }
            catch (IOException)
            {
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
