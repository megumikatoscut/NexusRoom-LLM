using System.Diagnostics;

namespace NexusRoom.Host.Agent;

public sealed class ModelGatewayTunnel(ILogger<ModelGatewayTunnel> logger) : BackgroundService
{
    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        var hosts = (Environment.GetEnvironmentVariable("NEXUSROOM_MODEL_GATEWAY_SSH_HOSTS") ?? "")
            .Split(',', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries);
        if (!OperatingSystem.IsWindows() || hosts.Length == 0
            || Environment.GetEnvironmentVariable("NEXUSROOM_MODEL_GATEWAY_TUNNEL") is "0" or "false")
            return;

        var key = Environment.GetEnvironmentVariable("NEXUSROOM_MODEL_GATEWAY_SSH_KEY");
        while (!stoppingToken.IsCancellationRequested)
        {
            foreach (var host in hosts)
            {
                if (stoppingToken.IsCancellationRequested) return;
                try
                {
                    await RunTunnel(host, key, stoppingToken);
                }
                catch (OperationCanceledException) when (stoppingToken.IsCancellationRequested) { return; }
                catch (Exception error)
                {
                    logger.LogWarning("Model SSH tunnel to {Host} stopped: {Error}", host, error.GetType().Name);
                }

                await Task.Delay(TimeSpan.FromSeconds(4), stoppingToken);
            }
        }
    }

    private async Task RunTunnel(string host, string? key, CancellationToken cancellation)
    {
        var start = new ProcessStartInfo
        {
            FileName = "ssh.exe",
            UseShellExecute = false,
            CreateNoWindow = true,
            RedirectStandardOutput = true,
            RedirectStandardError = true
        };
        if (!string.IsNullOrWhiteSpace(key))
        {
            start.ArgumentList.Add("-i");
            start.ArgumentList.Add(Path.GetFullPath(key));
        }
        foreach (var argument in new[]
        {
            "-N", "-T", "-o", "BatchMode=yes", "-o", "ExitOnForwardFailure=yes",
            "-o", "StrictHostKeyChecking=yes", "-o", "ConnectTimeout=8",
            "-o", "ServerAliveInterval=30", "-o", "ServerAliveCountMax=3",
            "-L", "127.0.0.1:18125:127.0.0.1:18123", "--", host
        })
            start.ArgumentList.Add(argument);

        using var process = Process.Start(start) ?? throw new InvalidOperationException("OpenSSH did not start");
        process.BeginOutputReadLine();
        process.BeginErrorReadLine();
        try
        {
            await process.WaitForExitAsync(cancellation);
            logger.LogWarning("Model SSH tunnel to {Host} exited with code {ExitCode}", host, process.ExitCode);
        }
        finally
        {
            if (!process.HasExited)
                try { process.Kill(entireProcessTree: true); }
                catch (InvalidOperationException) { }
        }
    }
}
