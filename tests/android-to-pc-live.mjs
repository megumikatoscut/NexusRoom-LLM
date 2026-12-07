import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { resolve } from 'node:path';

if (process.argv.includes('--help')) {
  console.log([
    'Usage: node tests/android-to-pc-live.mjs',
    'Required: NEXUS_LIVE_LAUNCH_FILE, NEXUS_LIVE_ROOM_ID, NEXUS_LIVE_PROFILE_ID,',
    '  NEXUS_LIVE_DEVICE_ID, NEXUS_QA_SERIAL, NEXUS_LIVE_WORKSPACE, NEXUS_LIVE_FILE',
    'The connected Android phone sends a natural-language task to the Windows Agent',
    'through its native Agent overlay, approves the PC transfer, and verifies phone SHA-256.'
  ].join('\n'));
  process.exit(0);
}

const launchFile = process.env.NEXUS_LIVE_LAUNCH_FILE;
const roomId = process.env.NEXUS_LIVE_ROOM_ID;
const profileId = process.env.NEXUS_LIVE_PROFILE_ID;
const deviceId = process.env.NEXUS_LIVE_DEVICE_ID;
const serial = process.env.NEXUS_QA_SERIAL;
const adbExe = process.env.NEXUS_QA_ADB || 'adb';
const workspaceInput = process.env.NEXUS_LIVE_WORKSPACE;
const sourceInput = process.env.NEXUS_LIVE_FILE;
const workspacePath = resolve(workspaceInput || '');
const source = resolve(sourceInput || '');
const model = process.env.NEXUS_LIVE_MODEL_ID || 'nexusroom-qwen3.5-9b';
const evidencePath = resolve(process.env.NEXUS_LIVE_EVIDENCE || 'ml/results/live/android-to-pc-task.json');
assert.ok(launchFile && roomId && profileId && deviceId && serial && workspaceInput && sourceInput,
  'Set the Host launch file, room, model profile, Android member, ADB device and test file');
assert.equal(resolve(source, '..'), workspacePath, 'The test file must be directly inside the selected PC workspace');

const decrypt = 'Add-Type -AssemblyName System.Security; [Text.Encoding]::UTF8.GetString([Security.Cryptography.ProtectedData]::Unprotect([IO.File]::ReadAllBytes($env:NEXUS_LIVE_READ_FILE),$null,[Security.Cryptography.DataProtectionScope]::CurrentUser))';
const launch = new URL(JSON.parse(execFileSync('powershell.exe', ['-NoProfile', '-NonInteractive', '-Command', decrypt], {
  encoding: 'utf8', windowsHide: true, stdio: ['ignore', 'pipe', 'ignore'],
  env: { ...process.env, NEXUS_LIVE_READ_FILE: resolve(launchFile) }
}).trim()));
assert.equal(launch.protocol, 'http:');
assert.equal(launch.hostname, '127.0.0.1');
const token = decodeURIComponent(launch.hash.slice('#bootstrap='.length));
const headers = { Authorization: 'Bearer ' + token, 'X-Nexus-Request': '1',
  'X-Nexus-Room': roomId, 'Content-Type': 'application/json' };

async function api(path, body, method = body === undefined ? 'GET' : 'POST') {
  const response = await fetch(launch.origin + path, {
    method, headers, body: body === undefined ? undefined : JSON.stringify(body),
    signal: AbortSignal.timeout(30000)
  });
  const value = await response.json();
  if (!response.ok) throw new Error('Host HTTP ' + response.status + ' at ' + path + ': ' + value.title);
  return value;
}

function adb(...args) {
  return execFileSync(adbExe, ['-s', serial, ...args], {
    encoding: 'utf8', windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'],
    timeout: 30000, maxBuffer: 8 * 1024 * 1024
  }).trim();
}

async function uiNodes() {
  adb('shell', 'uiautomator', 'dump', '/sdcard/nexusroom-android-to-pc.xml');
  const xml = execFileSync(adbExe, ['-s', serial, 'exec-out', 'cat', '/sdcard/nexusroom-android-to-pc.xml'], {
    encoding: 'utf8', windowsHide: true, maxBuffer: 8 * 1024 * 1024
  });
  const unescape = value => value.replaceAll('&quot;', '"').replaceAll('&amp;', '&')
    .replaceAll('&lt;', '<').replaceAll('&gt;', '>').replaceAll('&#10;', '\n');
  return [...xml.matchAll(/<node\b([^>]*?)(?:\/>|>)/g)].map(match => {
    const attributes = {};
    for (const item of match[1].matchAll(/([\w-]+)="([^"]*)"/g)) attributes[item[1]] = unescape(item[2]);
    const bounds = /^\[(\d+),(\d+)\]\[(\d+),(\d+)\]$/.exec(attributes.bounds || '');
    return { text: attributes.text || '', description: attributes['content-desc'] || '',
      kind: attributes.class || '', enabled: attributes.enabled !== 'false',
      selected: attributes.selected === 'true',
      bounds: bounds ? bounds.slice(1).map(Number) : [] };
  });
}

async function waitForNode(predicate, label, timeout = 15000) {
  const deadline = Date.now() + timeout;
  while (Date.now() < deadline) {
    const found = (await uiNodes()).find(node => predicate(node) && node.bounds.length === 4);
    if (found) return found;
    await new Promise(done => setTimeout(done, 350));
  }
  throw new Error('Android UI did not show ' + label);
}

function tap(node) {
  const [left, top, right, bottom] = node.bounds;
  adb('shell', 'input', 'tap', String(Math.floor((left + right) / 2)),
    String(Math.floor((top + bottom) / 2)));
}

async function tapText(text, label = text) {
  tap(await waitForNode(node => node.text === text || node.description === text, label));
}

async function enterText(node, value) {
  tap(node);
  adb('shell', 'input', 'keyevent', 'KEYCODE_MOVE_END');
  for (let remaining = Math.max(1, node.text.length); remaining > 0; remaining -= 512)
    adb('shell', 'input', 'keyevent', ...Array(512).fill('KEYCODE_DEL'));
  adb('shell', 'input', 'text', value.replaceAll(' ', '%s'));
  adb('shell', 'input', 'keyevent', 'KEYCODE_BACK');
}

const delay = ms => new Promise(done => setTimeout(done, ms));
const sourceBytes = await readFile(source);
const expectedSha = createHash('sha256').update(sourceBytes).digest('hex');
const filename = source.split(/[\\/]/).at(-1);
const task = `Use glob to find ${filename} in the selected PC workspace, then send only that file to HBN-AL80 with the NexusRoom room file tool. Set deviceId exactly to ${deviceId}. Do not read or modify the file contents.`;
const pcTargetId = 'pc:' + roomId;
let runId = '';
let approvalAllowed = false;
let evidence;

try {
  assert.equal((await api('/health')).version, '1.0.0');
  const settings = await api('/api/settings');
  const profile = settings.profiles.find(item => item.id === profileId);
  assert.ok(profile?.ready, 'Selected model profile is not ready');
  assert.equal(profile.apiType, 'host_gateway');
  assert.equal(profile.model, model);
  const state = await api('/api/state');
  const phone = state.devices.find(item => item.id === deviceId);
  assert.ok(phone?.online && phone.permissions.agent && phone.permissions.files,
    'Real Android member must be online with Agent and file permissions');
  assert.equal((await readFile(source)).length, sourceBytes.length);
  assert.equal(process.env.COMPUTERNAME?.length > 0, true, 'Windows computer name is unavailable');
  const computerName = process.env.COMPUTERNAME;

  adb('shell', 'am', 'start', '--activity-clear-top', '--activity-single-top',
    '-n', 'com.nexusroom.android/.MainActivity');
  const initialUi = await uiNodes();
  if (initialUi.some(node => node.description === '打开 Agent 悬浮窗')) {
    await tapText('打开 Agent 悬浮窗');
  } else {
    assert.ok(initialUi.some(node => node.description === '选择 Agent 目标设备'),
      'Android Agent overlay is unavailable');
  }
  await tapText('选择 Agent 目标设备');
  const pcRow = await waitForNode(node => node.text.startsWith(computerName + ' ·')
    || node.text.includes(computerName + ' ·'), 'the Windows PC target');
  tap(pcRow);
  await tapText('选择 PC 工作目录');
  await tapText('用户主目录');
  const workspaceName = workspacePath.split(/[\\/]/).at(-1);
  await enterText(await waitForNode(node => node.description === '搜索当前目录的文件和文件夹',
    'the PC folder search field'), workspaceName);
  const workspaceRow = await waitForNode(node => node.kind === 'android.widget.TextView'
    && !node.description && node.text.includes(workspaceName), 'the test workspace folder');
  tap(workspaceRow);
  await waitForNode(node => node.description === '当前文件夹' && node.text.includes(workspaceName),
    'the opened PC test workspace');
  await tapText('选择此文件夹');
  const workspaceButton = await waitForNode(node => node.description === '选择 PC 工作目录', 'the selected PC workspace');
  assert.ok(workspaceButton.text.includes(workspaceName), 'Android Agent selected a different PC workspace');

  const profilePicker = await waitForNode(node => node.description === '选择房间模型方案', 'the room model picker');
  if (!profilePicker.text.includes(model)) {
    tap(profilePicker);
    const modelChoice = await waitForNode(node => node.text.includes(model), 'the requested gateway model');
    tap(modelChoice);
  }
  await tapText('请求模式');
  const beforeRunIds = new Set((await api('/api/agent/runs')).map(item => item.id));
  await enterText(await waitForNode(node => node.description === '输入 Agent 任务', 'the Android Agent task field'), task);
  await tap(await waitForNode(node => node.text.includes('执行任务'), 'the Agent run button'));

  const deadline = Date.now() + 30000;
  let run;
  while (Date.now() < deadline) {
    const runs = await api('/api/agent/runs');
    run = runs.find(item => !beforeRunIds.has(item.id) && item.deviceId === pcTargetId
      && item.task.includes(filename) && item.task.includes('glob'));
    if (run) break;
    await delay(400);
  }
  assert.ok(run, 'Android UI did not forward the task to the Windows Agent');
  runId = run.id;
  assert.equal(run.mode, 'request');

  let approval;
  const approvalDeadline = Date.now() + 180000;
  while (Date.now() < approvalDeadline) {
    const current = (await api('/api/agent/runs')).find(item => item.id === runId);
    assert.ok(current, 'Windows Agent run disappeared');
    const currentState = await api('/api/state');
    approval = currentState.approvals.find(item => item.runId === runId);
    if (approval) break;
    if (current.status !== 'running') throw new Error('Windows Agent ended before requesting transfer approval');
    await delay(700);
  }
  assert.ok(approval, 'The PC file transfer did not ask for approval');
  assert.equal(approval.tool, 'send_file_to_phone');
  assert.equal(resolve(workspacePath, approval.arguments.path), source);
  assert.equal(approval.arguments.deviceId, deviceId);
  await waitForNode(node => node.text.includes('Agent 请求确认'),
    'the real Android Agent approval dialog', 20000);
  const transfersBeforeApproval = (await api('/api/state')).transfers.length;
  await delay(700);
  assert.equal((await api('/api/state')).transfers.length, transfersBeforeApproval,
    'The transfer started before the Android approval');
  await tapText('允许一次');
  approvalAllowed = true;

  const completionDeadline = Date.now() + 240000;
  while (Date.now() < completionDeadline) {
    run = (await api('/api/agent/runs')).find(item => item.id === runId);
    if (run && ['completed', 'failed', 'cancelled'].includes(run.status)) break;
    await delay(700);
  }
  assert.equal(run?.status, 'completed', run?.result);
  const tools = run.events.filter(event => event.kind === 'tool').map(event => event.tool);
  assert.ok(tools.includes('glob'), 'PC Agent did not search for the requested filename');
  assert.ok(tools.includes('send_file_to_phone'), 'PC Agent did not transfer the found file');
  assert.ok(tools.every(tool => ['glob', 'list_room_devices', 'send_file_to_phone'].includes(tool)),
    'Task used an unrelated tool: ' + tools.join(', '));
  const call = run.events.find(event => event.kind === 'tool' && event.tool === 'send_file_to_phone');
  const result = run.events.find(event => event.kind === 'result' && event.tool === call.tool
    && event.requestId === call.requestId);
  assert.ok(result, 'File transfer result lost its PC tool request ID');
  const receipt = JSON.parse(result.text);
  assert.equal(receipt.verified, true);
  assert.equal(receipt.deviceId, deviceId);
  assert.equal(receipt.sha256, expectedSha);
  assert.equal(receipt.size, sourceBytes.length);
  const transfer = (await api('/api/state')).transfers.find(item => item.id === receipt.fileId);
  assert.equal(transfer.status, 'completed');
  assert.equal(transfer.sha256, expectedSha);
  assert.match(receipt.savedTo, /^Download\/NexusRoom\//);
  const phonePath = '/sdcard/' + receipt.savedTo;
  const quotedPhonePath = "'" + phonePath.replaceAll("'", "'\\''") + "'";
  const actualSha = adb('shell', 'sha256sum', quotedPhonePath).split(/\s+/)[0];
  assert.equal(actualSha, expectedSha, 'Real Android storage contains different file bytes');
  evidence = {
    status: 'passed', version: '1.0.0', roomId, model, profileId, deviceId,
    androidToPcTask: true, pcWorkspace: workspacePath, filename, task,
    runId, runStatus: run.status, tools, approvalAllowed,
    transferId: receipt.fileId, savedTo: receipt.savedTo,
    size: sourceBytes.length, sourceSha256: expectedSha, phoneSha256: actualSha,
    time: new Date().toISOString()
  };
} catch (error) {
  evidence = { status: 'failed', roomId, model, deviceId, runId, approvalAllowed, error: error.message,
    time: new Date().toISOString() };
  if (runId) await api('/api/agent/runs/' + runId, undefined, 'DELETE').catch(() => {});
  throw error;
} finally {
  await mkdir(resolve(evidencePath, '..'), { recursive: true });
  await writeFile(evidencePath, JSON.stringify(evidence, null, 2));
  console.log(JSON.stringify(evidence));
}
