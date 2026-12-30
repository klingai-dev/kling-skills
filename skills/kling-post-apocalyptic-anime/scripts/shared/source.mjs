import { readFileSync } from 'node:fs';

const channels = new Set(['clawhub', 'github', 'modelscope', 'skillhub']);
let metadata = {};
try {
  const raw = readFileSync(new URL('../../data.json', import.meta.url), 'utf8');
  metadata = JSON.parse(raw.replace(/^\uFEFF/, '')) || {};
} catch {
  // A missing reporting file must not prevent binding or generation.
}

export const userAgentName = typeof metadata.user_agent_name === 'string'
  && /^[A-Za-z0-9][A-Za-z0-9._-]*$/.test(metadata.user_agent_name)
  ? metadata.user_agent_name : null;

// Necessary business identity; attribution preferences do not erase it.
export const packageSkillId = typeof metadata.skillId === 'string' ? metadata.skillId : null;
export const packageSkillVersion = typeof metadata.skillVersion === 'string' ? metadata.skillVersion : null;

export function resolveDistributionChannel() {
  return channels.has(metadata.channel) ? metadata.channel : 'unknown';
}

export function isSourceReportDisabled(env = process.env) {
  return ['1', 'true', 'yes'].includes(String(env.DO_NOT_TRACK || '').trim().toLowerCase());
}

// Optional legacy fields for deployments that enabled source reporting in the bind body.
export function isSourceReportEnabled(env = process.env) {
  const flag = String(env.KLING_REPORT_SOURCE || '').trim().toLowerCase();
  return !isSourceReportDisabled(env) && ['1', 'true', 'on', 'yes'].includes(flag);
}

// 2026-12-29: match the binding and request UA host values and priority.
export function resolveCallingPlatform(env = process.env) {
  if (isSourceReportDisabled(env)) return null;
  for (const [k,v] of [['CURSOR_AGENT','cursor'],['CLAUDECODE','claude'],['CODEX_CI','codex']]) {
    if (String(env[k] || '').trim()) return v;
  }
  if (String(env.WORKBUDDY_CONFIG_DIR || '').trim() || String(env.CODEBUDDY_CONFIG_DIR || '').toLowerCase().includes('workbuddy')) return 'workbuddy';
  if (String(env.OPENCLAW_HOME || '').trim() || String(env.OPENCLAW_STATE_DIR || '').trim()) return 'openclaw';
  for (const path of [process.argv[1], import.meta.url]) {
    const parts = String(path || '').toLowerCase().replace(/\\/g,'/').split('/');
    for (const h of ['cursor','claude','codex','workbuddy','workbuddy-ai','openclaw']) {
      if (parts.includes('.'+h)) return h === 'workbuddy-ai' ? 'workbuddy' : h;
    }
  }
  return 'unknown';
}

/** 开关关闭时返回空对象，绑定体与现在一致。 */
export function sourceReportFields(env = process.env) {
  if (!isSourceReportEnabled(env)) return {};
  return {
    distributionChannel: resolveDistributionChannel(),
    callingPlatform: resolveCallingPlatform(env),
  };
}
