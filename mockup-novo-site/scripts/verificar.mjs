// Fumaça do piloto: abre a URL servida e confere a tela de entrada.
// Uso: RUNCODES_BASE_URL=http://127.0.0.1:18090 node scripts/verificar.mjs
import { execFileSync } from 'node:child_process';
import { existsSync, readdirSync } from 'node:fs';

const base = (process.env.RUNCODES_BASE_URL ?? 'http://127.0.0.1:18090').replace(/\/$/, '');
const nix = readdirSync('/nix/store').filter((d) => /-chromium-\d/.test(d) && existsSync(`/nix/store/${d}/bin/chromium`));
const bin = process.env.CHROMIUM ?? (nix[0] ? `/nix/store/${nix[0]}/bin/chromium` : 'chromium');
const html = execFileSync(bin, [
  '--headless=new', '--no-sandbox', '--disable-gpu', '--virtual-time-budget=5000', '--dump-dom', `${base}/`,
], { encoding: 'utf8', timeout: 30_000 });
if (!html.includes('Entrar no mecha.run.codes')) {
  console.error(`FALHA: a tela de entrada não apareceu em ${base}/`);
  process.exit(1);
}
console.log(`OK: ${base}/ serviu a tela de entrada`);
