import assert from 'node:assert/strict';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';
import { ESLint } from 'eslint';

const lint = new ESLint({ cwd: fileURLToPath(new URL('../', import.meta.url)) });

test('UI modules can use browser APIs and generated bundles stay out of scope', async () => {
  const [result] = await lint.lintText('export const title = document.title;', {
    filePath: 'ui/nested/title.mjs',
  });
  assert.deepEqual(result.messages, []);
  assert.equal(await lint.isPathIgnored('ui/dist/assets/main.js'), true);
});

test('both module extensions reject errors even with an inline exemption', async () => {
  for (const extension of ['js', 'mjs']) {
    const [result] = await lint.lintText(`
      /* eslint-disable */
      export function read() {
        return { value: missing, value: 1 };
        window.close();
      }
    `, { filePath: `ui/nested/read.${extension}` });
    const errors = result.messages.filter(message => message.severity === 2);
    assert.deepEqual(errors.map(message => message.ruleId).sort(), [
      'no-dupe-keys', 'no-undef', 'no-unreachable',
    ]);
  }
});
