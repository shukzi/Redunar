import js from '@eslint/js';
import globals from 'globals';

export default [
  { ignores: ['ui/dist/**'] },
  {
    files: ['ui/**/*.{js,mjs}'],
    linterOptions: { noInlineConfig: true },
    languageOptions: { globals: globals.browser },
    rules: js.configs.recommended.rules,
  },
];
