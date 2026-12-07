package com.nexusroom.android;

import org.json.JSONArray;
import org.json.JSONObject;
import java.net.URI;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import okhttp3.Call;
import okhttp3.MediaType;
import okhttp3.OkHttpClient;
import okhttp3.Request;
import okhttp3.RequestBody;
import okhttp3.Response;

/** Model turns over a cloud endpoint or the paired Host's task-scoped gateway. */
final class AgentModelClient implements AutoCloseable {
    static final String GATEWAY = "host_gateway";
    static final class ToolCall {
        final String id, name;
        final JSONObject arguments;
        ToolCall(String id,String name,JSONObject arguments) {this.id=id;this.name=name;this.arguments=arguments;}
    }
    static final class Reply {
        final String text;
        final List<ToolCall> calls;
        final JSONObject chatMessage;
        final JSONArray responseOutput;
        Reply(String text,List<ToolCall> calls,JSONObject chatMessage,JSONArray responseOutput) {
            this.text=text;this.calls=calls;this.chatMessage=chatMessage;this.responseOutput=responseOutput;
        }
    }
    private final OkHttpClient client;
    private final RoomService.RoomLink gatewayLink;
    private final String endpoint,apiKey,model,apiType;
    private final AtomicBoolean cancelled=new AtomicBoolean();
    private volatile Call active;
    AgentModelClient(JSONObject plan,RoomService.RoomLink link,String taskId)throws Exception {
        apiType=plan.optString("apiType",plan.optString("interface","chat_completions")).toLowerCase(java.util.Locale.ROOT);
        model=plan.optString("model","").trim();
        if(model.isEmpty()||model.length()>200)throw new Exception("模型方案缺少有效的模型名");
        if(GATEWAY.equals(apiType)) {
            client=link.client;
            if(client==null)throw new Exception("电脑房间连接尚未就绪");
            gatewayLink=link;
            endpoint="/device/agent/model/"+taskId+"/v1/chat/completions";
            apiKey="";
            return;
        }
        if(!apiType.equals("responses")&&!apiType.equals("chat_completions")&&!apiType.equals("chat"))throw new Exception("模型接口只支持 Responses 或 Chat Completions");
        client=new OkHttpClient.Builder().connectTimeout(12,TimeUnit.SECONDS)
            .writeTimeout(20,TimeUnit.SECONDS).followRedirects(false).followSslRedirects(false).build();
        gatewayLink=null;
        apiKey=plan.optString("apiKey","").trim();
        if(apiKey.isEmpty()||apiKey.length()>4096)throw new Exception("模型方案缺少有效的 API Key");
        String url=plan.optString("apiUrl",plan.optString("baseUrl",plan.optString("url",plan.optString("endpoint","")))).trim();
        URI uri=new URI(url);
        if(!"https".equalsIgnoreCase(uri.getScheme())||uri.getHost()==null||uri.getUserInfo()!=null||uri.getFragment()!=null)
            throw new Exception("模型 API 地址必须是 HTTPS，且不能包含账号或片段");
        String path=uri.getPath()==null?"":uri.getPath().replaceAll("/+$","");
        if(path.endsWith("/chat/completions"))path=path.substring(0,path.length()-"/chat/completions".length());
        if(path.endsWith("/responses"))path=path.substring(0,path.length()-"/responses".length());
        if(!path.matches("(?i).*/v[0-9]+"))path+="/v1";
        String suffix=responses()?"/responses":"/chat/completions";
        endpoint=new URI(uri.getScheme(),null,uri.getHost(),uri.getPort(),path+suffix,null,null).toASCIIString();
    }
    boolean responses(){return apiType.equals("responses");}
    void cancel(){cancelled.set(true);Call call=active;if(call!=null)call.cancel();}
    @Override public void close(){
        cancel();
        if(gatewayLink==null){client.dispatcher().executorService().shutdown();client.connectionPool().evictAll();}
    }
    Reply complete(JSONArray history,String instructions,long timeoutMillis)throws Exception {
        if(timeoutMillis<=0)throw new java.util.concurrent.TimeoutException("Timeout: Agent 任务执行时限已到");
        JSONObject payload=new JSONObject().put("model",model).put("tools",AgentTools.definitions(responses()))
            .put("parallel_tool_calls",false);
        if(responses())payload.put("instructions",instructions).put("input",history).put("max_output_tokens",1600).put("store",false);
        else payload.put("messages",history).put("tool_choice","auto").put("max_completion_tokens",1600);
        Request.Builder builder=gatewayLink==null
            ?new Request.Builder().url(endpoint).header("Authorization","Bearer "+apiKey)
            :gatewayLink.request(endpoint);
        Request request=builder.header("Accept","application/json")
            .post(RequestBody.create(payload.toString(),MediaType.get("application/json; charset=utf-8"))).build();
        OkHttpClient requestClient=client.newBuilder()
            .readTimeout(timeoutMillis,TimeUnit.MILLISECONDS)
            .callTimeout(timeoutMillis,TimeUnit.MILLISECONDS)
            .build();
        Call call=requestClient.newCall(request);active=call;
        if(cancelled.get())call.cancel();
        try(Response response=call.execute()) {
            if(response.body()==null)throw new Exception("模型未返回内容");
            byte[] bytes=response.peekBody(1024*1024+1).bytes();
            if(bytes.length>1024*1024)throw new Exception("模型响应过大");
            String raw=new String(bytes,java.nio.charset.StandardCharsets.UTF_8);
            if(!response.isSuccessful()) {
                String message="";
                try{
                    JSONObject problem=new JSONObject(raw),error=problem.optJSONObject("error");
                    message=error==null?problem.optString("title",""):error.optString("message","");
                }catch(Exception ignored){}
                throw new Exception("模型 API HTTP "+response.code()+": "+shortError(message));
            }
            JSONObject root=new JSONObject(raw);
            return responses()?responseReply(root):chatReply(root);
        } finally {active=null;}
    }
    private String shortError(String value){String clean=apiKey.isEmpty()?value:value.replace(apiKey,"[redacted]");return clean.length()>240?clean.substring(0,240):clean;}
    private static Reply chatReply(JSONObject root)throws Exception {
        JSONArray choices=root.optJSONArray("choices");if(choices==null||choices.length()==0)throw new Exception("Chat Completions 没有 choices");
        JSONObject choice=choices.getJSONObject(0),message=choice.optJSONObject("message");if(message==null)throw new Exception("Chat Completions 缺少 message");
        if("length".equals(choice.optString("finish_reason")))throw new Exception("模型达到单轮输出上限");
        List<ToolCall> calls=new ArrayList<>();Set<String> ids=new HashSet<>();JSONArray rawCalls=message.optJSONArray("tool_calls");
        if(message.has("tool_calls")&&!message.isNull("tool_calls")&&rawCalls==null)
            throw new Exception("模型返回了无效的工具调用");
        if(rawCalls!=null)for(int i=0;i<rawCalls.length();i++) {
            JSONObject item=rawCalls.getJSONObject(i),function=item.optJSONObject("function");
            if(function==null)throw new Exception("模型工具调用缺少 function");
            String id=item.optString("id",""),name=function.optString("name","");
            if(id.isEmpty()||id.length()>160||name.isEmpty()||!ids.add(id))throw new Exception("模型工具调用 ID 或名称无效");
            JSONObject args=parseArguments(function.opt("arguments"));
            function.put("arguments",args.toString());
            item.put("type","function");
            calls.add(new ToolCall(id,name,args));
        }
        message.put("role","assistant");
        Object rawContent=message.opt("content");
        String text=rawContent instanceof String?(String)rawContent:"";
        return new Reply(text,calls,message,null);
    }
    private static Reply responseReply(JSONObject root)throws Exception {
        JSONArray output=root.optJSONArray("output");if(output==null)throw new Exception("Responses API 缺少 output");
        if("incomplete".equals(root.optString("status")))throw new Exception("模型输出未完成，请提高单轮输出额度");
        StringBuilder text=new StringBuilder();List<ToolCall> calls=new ArrayList<>();
        for(int i=0;i<output.length();i++) {
            JSONObject item=output.optJSONObject(i);if(item==null)continue;
            if("function_call".equals(item.optString("type")))calls.add(new ToolCall(item.getString("call_id"),item.getString("name"),parseArguments(item.opt("arguments"))));
            if("message".equals(item.optString("type"))) {
                JSONArray content=item.optJSONArray("content");if(content!=null)for(int j=0;j<content.length();j++) {
                    JSONObject part=content.optJSONObject(j);
                    if(part!=null&&"output_text".equals(part.optString("type")))text.append(part.optString("text"));
                }
            }
        }
        return new Reply(text.toString(),calls,null,output);
    }
    private static JSONObject parseArguments(Object raw)throws Exception {
        String value=raw==null?"{}":raw instanceof String||raw instanceof JSONObject?raw.toString():"";
        if(value.length()>32000)throw new Exception("模型工具参数过长");
        try{return new JSONObject(value);}catch(Exception e){throw new Exception("模型返回了无效的工具参数 JSON");}
    }
}
