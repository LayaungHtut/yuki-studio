import { spawn } from 'node:child_process';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(__dirname, '..');
const isWin = process.platform === 'win32';

const pyEnv = {
	...process.env,
	PYTHONPATH: [
		path.join(root, 'backend'),
		path.join(root, 'backend', '.venv', 'Lib', 'site-packages')
	].join(path.delimiter)
};

const backend = spawn('python', ['-m', 'uvicorn', 'yuki_backend.main:app', '--host', '127.0.0.1', '--port', '8000', '--reload'], {
	cwd: root,
	env: pyEnv,
	stdio: 'inherit'
});

const frontend = spawn(isWin ? 'npm.cmd' : 'npm', ['run', 'dev'], {
	cwd: root,
	stdio: 'inherit',
	shell: isWin
});

function shutdown() {
	backend.kill();
	frontend.kill();
	process.exit(0);
}

process.on('SIGINT', shutdown);
process.on('SIGTERM', shutdown);
backend.on('exit', (code) => {
	if (code && code !== 0) {
		frontend.kill();
		process.exit(code);
	}
});
frontend.on('exit', (code) => {
	backend.kill();
	process.exit(code ?? 0);
});
