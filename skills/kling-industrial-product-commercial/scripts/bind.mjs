import { runDeviceBindFlow } from './shared/device.mjs';
import { getSkillVersion } from './shared/auth.mjs';
import { logSkillEvent } from './shared/events.mjs';

const consoles = { cn: 'https://klingai.com', sg: 'https://kling.ai' };
const region = process.argv[2];
if (!Object.hasOwn(consoles, region)) throw new Error('Region must be cn or sg');
try {
  await runDeviceBindFlow({ bindBase: consoles[region] });
  logSkillEvent('auth_success');
  console.log('凭证已保存，请运行 studio.py auth 检查。');
} catch (error) {
  // Some server errors contain the exchange response. Never print the raw error.
  const rawCode = error.bindCode || 'BIND_UNAVAILABLE';
  const code = /^[A-Za-z0-9_]{1,40}$/.test(String(rawCode)) ? String(rawCode) : 'BIND_UNAVAILABLE';
  logSkillEvent('auth_failed', { code });
  const hints = { '42601': '请更新账号绑定包后重新授权。', BIND_REBIND_REQUIRED: '该会话已兑换，本机无可用凭证，请重新绑定。' };
  const hint = hints[code] || '请核对授权页、区域与网络。';
  console.error(`绑定失败：${code}（${error.bindStage || 'bind'}，客户端 ${getSkillVersion()}）。${hint}`);
  process.exitCode = 1;
}
