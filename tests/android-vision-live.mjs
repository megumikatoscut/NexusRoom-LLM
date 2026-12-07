import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { mkdir, writeFile } from 'node:fs/promises';
import { resolve } from 'node:path';

if (process.argv.includes('--help')) {
  console.log([
    'Usage: node tests/android-vision-live.mjs',
    'Required: NEXUS_LIVE_LAUNCH_FILE, NEXUS_LIVE_ROOM_ID, NEXUS_LIVE_PROFILE_ID, NEXUS_LIVE_DEVICE_ID',
    'The real Android AgentEngine captures the display with its screenshot tool and reads the app title.'
  ].join('\n'));
  process.exit(0);
}

const launchFile = process.env.NEXUS_LIVE_LAUNCH_FILE;
const roomId = process.env.NEXUS_LIVE_ROOM_ID;
const profileId = process.env.NEXUS_LIVE_PROFILE_ID;
const deviceId = process.env.NEXUS_LIVE_DEVICE_ID;
const evidencePath = resolve(process.env.NEXUS_LIVE_EVIDENCE || 'ml/results/live/android-vision.json');
assert.ok(launchFile && roomId && profileId && deviceId,
  'Set the isolated Host launch file, room, model profile and real Android member');

const decrypt = 'Add-Type -AssemblyName System.Security; [Text.Encoding]::UTF8.GetString([Security.Cryptography.ProtectedData]::Unprotect([IO.File]::ReadAllBytes($env:NEXUS_VISION_LAUNCH_FILE),$null,[Security.Cryptography.DataProtectionScope]::CurrentUser))';
const launch = new URL(JSON.parse(execFileSync('powershell.exe', ['-NoProfile', '-NonInteractive', '-Command', decrypt], {
  encoding: 'utf8', windowsHide: true, stdio: ['ignore', 'pipe', 'ignore'],
  env: { ...process.env, NEXUS_VISION_LAUNCH_FILE: resolve(launchFile) }
}).trim()));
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

const delay = ms => new Promise(done => setTimeout(done, ms));
const settings = await api('/api/settings');
const profile = settings.profiles.find(item => item.id === profileId);
assert.ok(profile?.ready && profile.apiType === 'host_gateway', 'The selected local model profile is not ready');
const state = await api('/api/state');
const phone = state.devices.find(item => item.id === deviceId);
assert.ok(phone?.online && phone.permissions.agent && phone.permissions.control
  && phone.permissions.screenAllowed, 'The real Android room lacks Agent or authorized screen access');

const task = 'Use the screenshot tool to capture this phone screen and read the product name shown in the app title. Reply with the exact product name. Do not use any other tool.';
const started = await api('/api/agent/runs', {
  deviceId, mode: 'automatic', profileId, task
});
let run;
const deadline = Date.now() + 240000;
while (Date.now() < deadline) {
  run = (await api('/api/agent/runs')).find(item => item.id === started.id);
  if (run && ['completed', 'failed', 'cancelled'].includes(run.status)) break;
  await delay(800);
}
if (run?.status === 'running') await api('/api/agent/runs/' + started.id, undefined, 'DELETE').catch(() => {});

const tools = (run?.events || []).filter(event => event.kind === 'tool').map(event => event.tool);
const finalEvent = run?.events?.findLast(event => event.kind === 'completed');
const resultText = finalEvent?.text || run?.result || '';
const result = {
  status: run?.status === 'completed' && tools.length === 1 && tools[0] === 'screenshot'
    && /(NexusRoom|Nexus Agent)/i.test(resultText) ? 'passed' : 'failed',
  model: profile.model, roomId, deviceId, runId: started.id, runStatus: run?.status,
  tools, result: resultText, time: new Date().toISOString()
};
await mkdir(resolve(evidencePath, '..'), { recursive: true });
await writeFile(evidencePath, JSON.stringify(result, null, 2));
console.log(JSON.stringify(result));
if (result.status !== 'passed') process.exitCode = 1;
