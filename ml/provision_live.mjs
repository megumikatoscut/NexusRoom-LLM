import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {resolve} from 'node:path';

const launchFile = resolve(process.env.NEXUS_LIVE_LAUNCH_FILE || '');
const model = process.env.NEXUS_MODEL_ID || 'nexusroom-qwen3.5-4b';
if (!process.env.NEXUS_LIVE_LAUNCH_FILE) throw new Error('NEXUS_LIVE_LAUNCH_FILE is required');
const script = "Add-Type -AssemblyName System.Security; $bytes=[IO.File]::ReadAllBytes($env:NEXUS_LIVE_LAUNCH_FILE); [Text.Encoding]::UTF8.GetString([Security.Cryptography.ProtectedData]::Unprotect($bytes,$null,[Security.Cryptography.DataProtectionScope]::CurrentUser))";
const value = execFileSync('powershell.exe', ['-NoProfile', '-NonInteractive', '-Command', script], {
  encoding: 'utf8', windowsHide: true, stdio: ['ignore', 'pipe', 'ignore'],
  env: {...process.env, NEXUS_LIVE_LAUNCH_FILE: launchFile}
}).trim();
const launch = new URL(JSON.parse(value));
assert.equal(launch.hostname, '127.0.0.1');
const token = decodeURIComponent(launch.hash.slice('#bootstrap='.length));
const request = async (path, body, method = body === undefined ? 'GET' : 'POST') => {
  const response = await fetch(launch.origin + path, {
    method, headers: {Authorization: 'Bearer ' + token, 'X-Nexus-Request': '1', 'Content-Type': 'application/json'},
    body: body === undefined ? undefined : JSON.stringify(body)
  });
  const result = await response.json();
  if (!response.ok) throw new Error('Host HTTP ' + response.status + ' at ' + path + ': ' + result.title);
  return result;
};
const settings = await request('/api/settings');
let profile = settings.profiles.find(item => item.apiType === 'host_gateway' && item.model === model);
const payload = {name: 'NexusRoom Qwen3.5 ' + model.split('-').at(-1), apiType: 'host_gateway',
  apiUrl: '', model, apiKey: '', maxCalls: 24, maxSteps: 24, timeoutSeconds: 900};
profile = profile
  ? await request('/api/settings/profiles/' + profile.id, payload, 'PUT')
  : await request('/api/settings/profiles', payload);
await request('/api/settings/profiles/' + profile.id + '/default', {});
await request('/api/settings/pc-agent', {enabled: true});
const invitation = await request('/api/invitation');
assert.equal(profile.ready, true);
assert.equal(profile.hasKey, false);
console.log(JSON.stringify({roomId: invitation.roomId, profileId: profile.id,
  model: profile.model, profileReady: profile.ready, fingerprintPrefix: invitation.fingerprint.slice(0, 16)}));
