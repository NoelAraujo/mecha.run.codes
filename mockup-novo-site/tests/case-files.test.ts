import assert from 'node:assert/strict';
import test from 'node:test';
import { caseFieldContent } from '../src/case-files.ts';

test('mantém conteúdo stdin/stdout como texto, inclusive vazio', () => {
  assert.deepEqual(caseFieldContent('entrada\n', undefined, undefined, false), {
    kind: 'text', text: 'entrada\n',
  });
  assert.deepEqual(caseFieldContent('', undefined, undefined, false), {
    kind: 'text', text: '',
  });
});

test('decodifica arquivos Base64 e mantém nome e conteúdo para prévia e download', () => {
  assert.deepEqual(caseFieldContent('', 'bGluaGEgMQo=', 'entrada.txt', true), {
    kind: 'file', filename: 'entrada.txt', text: 'linha 1\n', base64: 'bGluaGEgMQo=',
  });
});

test('trata arquivo vazio como válido e conteúdo ausente como indisponível', () => {
  assert.deepEqual(caseFieldContent('', '', 'resultado.txt', true), {
    kind: 'file', filename: 'resultado.txt', text: '', base64: '',
  });
  assert.deepEqual(caseFieldContent('', undefined, 'resultado.txt', true), {
    kind: 'file-unavailable', filename: 'resultado.txt',
  });
});

test('não deixa Base64 ou UTF-8 inválido derrubar a visualização do caso', () => {
  assert.deepEqual(caseFieldContent('', '!!!', 'entrada.txt', true), {
    kind: 'file-invalid', filename: 'entrada.txt',
  });
  assert.deepEqual(caseFieldContent('', '/w==', 'entrada.txt', true), {
    kind: 'file-invalid', filename: 'entrada.txt',
  });
});
