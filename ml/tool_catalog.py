"""Focus large tool catalogs on the file-transfer intent in the latest user turn."""

import json
import re


PC_TO_PHONE = ("glob", "list_room_devices", "send_file_to_phone")
PHONE_TO_PC = ("find_phone_files", "list_phone_files", "send_file_to_pc")


def latest_user_text(messages):
    result = ""
    for message in messages if isinstance(messages, list) else ():
        if not isinstance(message, dict) or message.get("role") != "user":
            continue
        content = message.get("content")
        if isinstance(content, str):
            result = content
        elif isinstance(content, list):
            result = " ".join(part.get("text", "") for part in content
                              if isinstance(part, dict) and part.get("type") == "text")
    return result.casefold()


def _transfer_request_text(messages):
    for message in reversed(messages if isinstance(messages, list) else ()):
        if not isinstance(message, dict) or message.get("role") != "user":
            continue
        content = message.get("content")
        if isinstance(content, str):
            text = content.casefold()
        elif isinstance(content, list):
            text = " ".join(part.get("text", "") for part in content
                            if isinstance(part, dict) and isinstance(part.get("text"), str)).casefold()
        else:
            continue
        has_file = any(term in text for term in ("file", "document", "文件", "文档"))
        has_send = any(term in text for term in ("send", "transfer", "deliver", "发", "传"))
        if has_file and has_send:
            return text
    return latest_user_text(messages)


def transfer_direction(messages, tools):
    text = _transfer_request_text(messages)
    names = {
        item.get("function", {}).get("name")
        for item in tools if isinstance(item, dict) and isinstance(item.get("function"), dict)
    }
    has_file = any(term in text for term in ("file", "document", "文件", "文档"))
    has_send = any(term in text for term in ("send", "transfer", "deliver", "发", "传"))
    if not has_file or not has_send:
        return None

    if "send_file_to_pc" in names and any(term in text for term in ("pc", "computer", "windows", "电脑")):
        return "phone_to_pc"
    if "send_file_to_phone" in names and any(
        term in text for term in ("phone", "android", "mobile", "手机", "hbn-al80")
    ):
        return "pc_to_phone"
    return None


def focus_tools(messages, tools):
    if not isinstance(tools, list) or not tools:
        return tools

    direction = transfer_direction(messages, tools)
    if direction is None:
        return tools
    selected_names = set(PC_TO_PHONE if direction == "pc_to_phone" else PHONE_TO_PC)

    selected = [item for item in tools if isinstance(item, dict)
                and isinstance(item.get("function"), dict)
                and item["function"].get("name") in selected_names]
    next_tool = transfer_tool_choice(messages, selected)
    if next_tool and next_tool != "none":
        selected = [item for item in selected
                    if item["function"].get("name") == next_tool]
    return selected or tools


def _content_text(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(part.get("text", "") for part in content
                        if isinstance(part, dict) and isinstance(part.get("text"), str))
    return ""


def _tool_arguments(messages, result_index, call_id):
    for message in reversed(messages[:result_index]):
        if not isinstance(message, dict) or message.get("role") != "assistant":
            continue
        for call in reversed(message.get("tool_calls") or []):
            if not isinstance(call, dict) or call.get("id") != call_id:
                continue
            function = call.get("function")
            if not isinstance(function, dict):
                return {}
            arguments = function.get("arguments", {})
            if isinstance(arguments, str):
                try:
                    arguments = json.loads(arguments)
                except json.JSONDecodeError:
                    return {}
            return arguments if isinstance(arguments, dict) else {}
    return {}


def _last_tool_result(messages):
    last_user_index = max(
        (index for index, message in enumerate(messages)
         if isinstance(message, dict) and message.get("role") == "user"),
        default=-1,
    )
    for index in range(len(messages) - 1, last_user_index, -1):
        message = messages[index]
        if not isinstance(message, dict) or message.get("role") != "tool":
            continue
        call_id = message.get("tool_call_id")
        name = message.get("name")
        arguments = _tool_arguments(messages, index, call_id) if isinstance(call_id, str) else {}
        if not isinstance(name, str) and isinstance(call_id, str):
            for prior in reversed(messages[:index]):
                if not isinstance(prior, dict) or prior.get("role") != "assistant":
                    continue
                for call in reversed(prior.get("tool_calls") or []):
                    if isinstance(call, dict) and call.get("id") == call_id:
                        function = call.get("function")
                        if isinstance(function, dict):
                            name = function.get("name")
                        break
                if isinstance(name, str):
                    break
        if isinstance(name, str):
            return name, message, arguments
    return None


def _result_json(message):
    content = _content_text(message.get("content"))
    try:
        return json.loads(content)
    except (TypeError, json.JSONDecodeError):
        return None


def _tool_result_succeeded(message):
    if message.get("is_error") is True or message.get("isError") is True or message.get("error"):
        return False
    value = _result_json(message)
    if isinstance(value, dict) and (value.get("isError") is True or value.get("error")):
        return False
    content = _content_text(message.get("content")).strip().casefold()
    if not content or content.startswith(("error:", "hostfileerror:", "permissiondenied:",
                                         "toolunavailable:", "invalidarguments:")):
        return False
    if any(marker in content for marker in ("no files found", "no matches", "0 files found")):
        return False
    return True


def transfer_device_id(messages, tools):
    if transfer_direction(messages, tools) != "pc_to_phone":
        return None
    previous = _last_tool_result(messages)
    if previous is None or previous[0] != "list_room_devices" \
            or not _tool_result_succeeded(previous[1]):
        return None
    value = _result_json(previous[1])
    devices = value.get("devices") if isinstance(value, dict) else None
    if not isinstance(devices, list):
        return None
    phones = [device for device in devices if isinstance(device, dict)
              and device.get("type") == "android" and device.get("online") is True
              and device.get("filesAllowed") is True]
    if not phones:
        return None
    request = _transfer_request_text(messages)
    explicit_id = re.search(r"\b[a-f0-9]{32}\b", request)
    if explicit_id:
        matches = [device for device in phones
                   if explicit_id.group(0) in {device.get("deviceId"), device.get("id")}]
        if len(matches) == 1:
            return matches[0].get("deviceId") or matches[0].get("id")
        return None
    named = [device for device in phones if any(
        isinstance(device.get(field), str) and device[field].casefold() in request
        for field in ("deviceId", "id", "name", "model") if device.get(field)
    )]
    if len(named) == 1:
        return named[0].get("deviceId") or named[0].get("id")
    if not named and ("hbn-" in request or "deviceid" in request or "device id" in request):
        return None
    if not named and len(phones) == 1:
        return phones[0].get("deviceId") or phones[0].get("id")
    return None


def _unique_phone_file(message, arguments):
    value = _result_json(message)
    files = value.get("files") if isinstance(value, dict) else value if isinstance(value, list) else None
    if not isinstance(files, list) or not files:
        return False
    query = arguments.get("query")
    if not isinstance(query, str) or not query.strip():
        return len(files) == 1
    query = query.strip().casefold()
    exact = [item for item in files if isinstance(item, dict)
             and isinstance(item.get("name"), str) and item["name"].casefold() == query]
    matches = exact or [item for item in files if isinstance(item, dict)
                        and isinstance(item.get("name"), str) and query in item["name"].casefold()]
    return len(matches) == 1


def transfer_tool_choice(messages, tools):
    """Return the next safe file-transfer function or none after a verified send."""
    direction = transfer_direction(messages, tools)
    if direction is None:
        return None
    names = {item["function"]["name"] for item in tools
             if isinstance(item, dict) and isinstance(item.get("function"), dict)
             and isinstance(item["function"].get("name"), str)}
    previous = _last_tool_result(messages)
    if previous is None:
        return None
    name, result, arguments = previous
    if not _tool_result_succeeded(result):
        return None

    if direction == "pc_to_phone":
        if name == "glob" and "list_room_devices" in names:
            return "list_room_devices"
        if name == "list_room_devices" and "send_file_to_phone" in names \
                and transfer_device_id(messages, tools):
            return "send_file_to_phone"
        if name == "send_file_to_phone":
            value = _result_json(result)
            if isinstance(value, dict) and value.get("verified") is True:
                return "none"

    if direction == "phone_to_pc":
        if name in {"find_phone_files", "list_phone_files"} and "send_file_to_pc" in names \
                and _unique_phone_file(result, arguments):
            return "send_file_to_pc"
        if name == "send_file_to_pc":
            value = _result_json(result)
            if isinstance(value, dict) and value.get("uploaded") is True:
                return "none"
    return None


def limit_transfer_calls(messages, tools, calls):
    if transfer_direction(messages, tools) is not None and len(calls) > 1:
        return calls[:1]
    return calls
