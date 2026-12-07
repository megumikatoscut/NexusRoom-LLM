"""Read the agent tool contracts from NexusRoom and the locked Harness source."""
import argparse
import ast
import json
from pathlib import Path
import re
import subprocess
import tarfile


ROOT = Path(__file__).resolve().parents[1]
HOST_AGENT = Path("src/NexusRoom.Host/Agent")
ANDROID = Path("android/app/src/main/java/com/nexusroom/android/AgentTools.java")
HARNESS_SNAPSHOT = "deepseek-harness/snapshots/session/text-turn/tool-schemas.expected.json"


def function(name, description, parameters):
    return {"type": "function", "function": dict(name=name, description=description, parameters=parameters)}


def prop(kind, description, **constraints):
    return dict(type=kind, description=description, **constraints)


def schema(properties, *required):
    return dict(type="object", properties=properties, required=list(required), additionalProperties=False)


def pairs(*values):
    return dict(zip(values[::2], values[1::2], strict=True))


def android_tools(path):
    def definition(name, description, capability, approval, parameters):
        return function(name, description, parameters)

    operations = {
        "add": definition, "schema": schema, "props": pairs, "p": prop,
        "enumeration": lambda description, *values: prop("string", description, enum=list(values)),
        "strings": lambda description: prop("array", description, items=prop("string", "Device ID or exact name/model"), maxItems=32),
    }

    def read(node):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value
        if isinstance(node, ast.Name) and node.id in {"true", "false"}:
            return node.id == "true"
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and not node.keywords:
            return operations[node.func.id](*(read(arg) for arg in node.args))
        raise ValueError(f"Unsupported Android schema expression {ast.dump(node)}")

    lines = (line.strip().rstrip(";") for line in path.read_text(encoding="utf-8").splitlines())
    return [read(ast.parse(line, mode="eval").body) for line in lines if line.startswith('add("')]


def external_pc_tools(path):
    # PcTools implements these tools behind ToolService. Native Harness uses its
    # own registry, so these definitions must not be added to Harness examples.
    pattern = re.compile(r'Def\("(pc_\w+)","([^"]*)",new\s*{([^}]*)}([^)]*)\)')
    fields = re.compile(r'(\w+)=(Str|Number)\("([^"]*)"\)')
    source = path.read_text(encoding="utf-8")
    return [
        function(name, description, schema(
            {field: prop("string" if kind == "Str" else "number", meaning)
             for field, kind, meaning in fields.findall(properties)},
            *re.findall(r'"([^"]+)"', required),
        ))
        for name, description, properties, required in pattern.findall(source)
    ]


def harness_tools(root, node):
    path = root / HOST_AGENT / "harness-room-files.mjs"
    script = """
      const { apply } = await import(process.argv[1])
      const definitions = []
      apply({tools: {register: (def) => definitions.push(def)}, systemPrompt: {section() {}}},
        {pipeName: 'NexusRoom-RoomFiles-' + '0'.repeat(32)})
      process.stdout.write(JSON.stringify(definitions))
    """
    room_tools = json.loads(subprocess.check_output(
        [node, "--input-type=module", "-e", script, path.as_uri()], encoding="utf-8"
    ))
    with tarfile.open(root / "third_party/deepseek-harness-source.tar.gz") as archive:
        snapshot = json.load(archive.extractfile(HARNESS_SNAPSHOT))
    # Use the pinned Harness SDK schemas for read-only Windows file discovery.
    filesystem = [tool for tool in snapshot["initial"] if tool["name"] in {"glob", "grep", "read", "read_image"}]
    return [function(tool["name"], tool["description"], tool["parameters"]) for tool in room_tools + filesystem]


def load_catalogs(root=ROOT, node="node"):
    catalogs = {
        "pc": harness_tools(root, node),
        "android": android_tools(root / ANDROID),
        "external": external_pc_tools(root / HOST_AGENT / "ToolService.cs"),
    }
    return {target: {tool["function"]["name"]: tool for tool in tools} for target, tools in catalogs.items()}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--node", default="node")
    parser.add_argument("--output", type=Path, default=Path(__file__).with_name("data") / "tools.json")
    args = parser.parse_args()
    catalogs = load_catalogs(node=args.node)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(catalogs, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print({target: len(tools) for target, tools in catalogs.items()})


if __name__ == "__main__":
    main()
