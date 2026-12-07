using System.Net;
using System.Net.Http.Headers;
using System.Net.Http.Json;
using System.Text.Json;
using NexusRoom.Host.Core;

namespace NexusRoom.Host.Agent;

public sealed class ModelGateway : IDisposable
{
    public const string ProfileType = "host_gateway";
    private static readonly string[] ForwardFields =
        ["messages", "tools", "tool_choice", "parallel_tool_calls", "max_completion_tokens", "stream"];
    private readonly HttpClient http = new(new SocketsHttpHandler { AllowAutoRedirect = false, UseProxy = false })
    {
        Timeout = Timeout.InfiniteTimeSpan
    };

    private static Uri BaseUri()
    {
        var setting = Environment.GetEnvironmentVariable("NEXUSROOM_MODEL_GATEWAY_URL") ?? "http://127.0.0.1:18125/v1";
        if (!Uri.TryCreate(setting, UriKind.Absolute, out var url) || url.Scheme != Uri.UriSchemeHttp
            || !IPAddress.TryParse(url.Host.Trim('[', ']'), out var address) || !IPAddress.IsLoopback(address)
            || url.AbsolutePath.TrimEnd('/') != "/v1" || url.UserInfo.Length != 0 || url.Query.Length != 0 || url.Fragment.Length != 0)
            throw new ApiException(503, "模型网关需要 Host 上的 HTTP 回环 SSH 转发地址，路径为 /v1");
        return url;
    }

    public static void Validate(AgentProfile profile)
    {
        if (string.IsNullOrWhiteSpace(profile.Model)) throw new ApiException(409, "请先配置模型名称");
        if (profile.ApiType == ProfileType)
        {
            _ = BaseUri();
            if (string.IsNullOrWhiteSpace(Environment.GetEnvironmentVariable("NEXUSROOM_MODEL_GATEWAY_KEY")))
                throw new ApiException(503, "Host 模型隧道尚未取得推理服务凭据");
            return;
        }
        AgentRunner.ValidatePhoneProfileUrl(profile.ApiUrl);
        if (profile.ApiKey.Length == 0) throw new ApiException(409, "请先配置模型方案的 API Key");
    }

    public static AgentProfile ForHost(AgentProfile profile)
    {
        Validate(profile);
        if (profile.ApiType != ProfileType) return profile;
        return new AgentProfile
        {
            Id = profile.Id, Name = profile.Name, ApiType = "chat_completions",
            ApiUrl = BaseUri().AbsoluteUri.TrimEnd('/'), ApiKey = UpstreamKey(), Model = profile.Model,
            MaxCalls = profile.MaxCalls, MaxSteps = profile.MaxSteps, TimeoutSeconds = profile.TimeoutSeconds
        };
    }

    public static bool IsConfigured(AgentProfile profile) =>
        !string.IsNullOrWhiteSpace(profile.Model) && (profile.ApiType == ProfileType || profile.ApiKey.Length > 0);

    private static string UpstreamKey() => Environment.GetEnvironmentVariable("NEXUSROOM_MODEL_GATEWAY_KEY") is { Length: > 0 } key
        ? key : "nexusroom-local";

    private static JsonElement[] RequestTools(JsonElement body, JsonElement tools)
    {
        if (tools.ValueKind != JsonValueKind.Array) return [];
        var catalog = tools.EnumerateArray().ToArray();
        if (catalog.Length <= 20) return catalog;

        var transferTools = TransferTools(body);
        if (transferTools is null) return catalog;

        var focused = catalog.Where(tool => tool.TryGetProperty("function", out var function)
            && function.TryGetProperty("name", out var name)
            && name.ValueKind == JsonValueKind.String
            && transferTools.Contains(name.GetString()!, StringComparer.Ordinal)).ToArray();
        return focused.Length > 0 ? focused : catalog;
    }

    private static string[]? TransferTools(JsonElement body)
    {
        if (!body.TryGetProperty("messages", out var messages) || messages.ValueKind != JsonValueKind.Array)
            return null;

        var lastUser = "";
        foreach (var message in messages.EnumerateArray())
        {
            if (message.ValueKind != JsonValueKind.Object || !message.TryGetProperty("role", out var role)
                || role.ValueKind != JsonValueKind.String || role.GetString() != "user"
                || !message.TryGetProperty("content", out var content)) continue;
            if (content.ValueKind == JsonValueKind.String) lastUser = content.GetString() ?? "";
            else if (content.ValueKind == JsonValueKind.Array)
            {
                var text = new System.Text.StringBuilder();
                foreach (var part in content.EnumerateArray())
                    if (part.ValueKind == JsonValueKind.Object && part.TryGetProperty("type", out var type)
                        && type.ValueKind == JsonValueKind.String && type.GetString() == "text"
                        && part.TryGetProperty("text", out var value) && value.ValueKind == JsonValueKind.String)
                        text.Append(value.GetString()).Append(' ');
                lastUser = text.ToString();
            }
        }

        var request = lastUser.ToLowerInvariant();
        var file = request.Contains("file", StringComparison.Ordinal) || request.Contains("document", StringComparison.Ordinal)
            || request.Contains("文件", StringComparison.Ordinal) || request.Contains("文档", StringComparison.Ordinal);
        var transfer = request.Contains("send", StringComparison.Ordinal) || request.Contains("transfer", StringComparison.Ordinal)
            || request.Contains("deliver", StringComparison.Ordinal) || request.Contains("发", StringComparison.Ordinal)
            || request.Contains("传", StringComparison.Ordinal) || request.Contains("发送", StringComparison.Ordinal);
        var phone = request.Contains("phone", StringComparison.Ordinal) || request.Contains("android", StringComparison.Ordinal)
            || request.Contains("mobile", StringComparison.Ordinal) || request.Contains("手机", StringComparison.Ordinal)
            || request.Contains("hbn-al80", StringComparison.Ordinal);
        if (!file || !transfer || !phone) return null;

        var toPc = request.Contains("send_file_to_pc", StringComparison.Ordinal)
            || request.Contains("to pc", StringComparison.Ordinal)
            || request.Contains("to computer", StringComparison.Ordinal)
            || request.Contains("电脑", StringComparison.Ordinal)
            || request.Contains("windows", StringComparison.Ordinal);
        return toPc
            ? ["find_phone_files", "list_phone_files", "send_file_to_pc"]
            : ["glob", "list_room_devices", "send_file_to_phone"];
    }

    public async Task Forward(HttpContext context, string model, CancellationToken cancellation)
    {
        if (!context.Request.HasJsonContentType()) throw new ApiException(415, "模型请求必须使用 JSON");
        using var document = await JsonDocument.ParseAsync(context.Request.Body, cancellationToken: cancellation);
        var body = document.RootElement;
        if (body.ValueKind != JsonValueKind.Object || !body.TryGetProperty("model", out var requested)
            || requested.ValueKind != JsonValueKind.String || requested.GetString() != model)
            throw new ApiException(400, "模型名称必须与当前任务方案一致");
        if (!body.TryGetProperty("messages", out var messages) || messages.ValueKind != JsonValueKind.Array
            || messages.GetArrayLength() is < 1 or > 250)
            throw new ApiException(400, "模型消息数量无效");

        foreach (var message in messages.EnumerateArray())
        {
            if (message.ValueKind != JsonValueKind.Object) throw new ApiException(400, "模型消息格式无效");
            if (!message.TryGetProperty("content", out var parts) || parts.ValueKind != JsonValueKind.Array) continue;
            foreach (var part in parts.EnumerateArray())
            {
                if (part.ValueKind != JsonValueKind.Object || !part.TryGetProperty("type", out var type)
                    || type.ValueKind != JsonValueKind.String) throw new ApiException(400, "模型消息内容格式无效");
                if (type.GetString() == "text") continue;
                if (type.GetString() != "image_url" || !part.TryGetProperty("image_url", out var image)
                    || image.ValueKind != JsonValueKind.Object || !image.TryGetProperty("url", out var url)
                    || url.ValueKind != JsonValueKind.String || !InlineImage(url.GetString()))
                    throw new ApiException(400, "网关图像必须为内嵌 JPEG、PNG 或 WebP");
            }
        }

        var payload = new Dictionary<string, object> { ["model"] = model };
        foreach (var key in ForwardFields)
            if (key != "tools" && body.TryGetProperty(key, out var value)) payload[key] = value;
        if (body.TryGetProperty("tools", out var tools)) payload["tools"] = RequestTools(body, tools);
        payload["max_completion_tokens"] = body.TryGetProperty("max_completion_tokens", out var maximum)
            && maximum.ValueKind == JsonValueKind.Number && maximum.TryGetInt32(out var tokens)
            ? Math.Clamp(tokens, 1, 1600) : 1600;

        using var request = new HttpRequestMessage(HttpMethod.Post, BaseUri().AbsoluteUri.TrimEnd('/') + "/chat/completions");
        request.Headers.Authorization = new AuthenticationHeaderValue("Bearer", UpstreamKey());
        request.Content = JsonContent.Create(payload);
        HttpResponseMessage response;
        try { response = await http.SendAsync(request, HttpCompletionOption.ResponseHeadersRead, cancellation); }
        catch (HttpRequestException) { throw new ApiException(502, "无法连接模型服务，请检查 SSH 隧道和推理服务"); }
        using (response)
        {
            if (!response.IsSuccessStatusCode) throw new ApiException(502, $"模型服务返回 HTTP {(int)response.StatusCode}");
            var media = response.Content.Headers.ContentType?.MediaType;
            if (media is not ("application/json" or "text/event-stream"))
                throw new ApiException(502, "模型服务返回了不支持的响应格式");
            context.Response.ContentType = media + "; charset=utf-8";
            context.Features.Get<Microsoft.AspNetCore.Http.Features.IHttpResponseBodyFeature>()?.DisableBuffering();
            await using var source = await response.Content.ReadAsStreamAsync(cancellation);
            var buffer = new byte[8192];
            int total = 0;
            while (true)
            {
                var read = await source.ReadAsync(buffer.AsMemory(), cancellation);
                if (read == 0) break;
                total += read;
                if (total > 2 * 1024 * 1024)
                {
                    context.Abort();
                    return;
                }
                await context.Response.Body.WriteAsync(buffer.AsMemory(0, read), cancellation);
                if (media == "text/event-stream") await context.Response.Body.FlushAsync(cancellation);
            }
        }
    }

    private static bool InlineImage(string? value) => value is { Length: <= 800_000 }
        && (value.StartsWith("data:image/jpeg;base64,", StringComparison.Ordinal)
            || value.StartsWith("data:image/png;base64,", StringComparison.Ordinal)
            || value.StartsWith("data:image/webp;base64,", StringComparison.Ordinal));

    public void Dispose() => http.Dispose();
}
