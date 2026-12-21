import crypto from 'node:crypto';
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import {spawn, spawnSync} from 'node:child_process';
import express from 'express';
import {createServer as createViteServer} from 'vite';

const PORT = Number(process.env.PORT || 3000);
const FASTAPI_HOST = '127.0.0.1';
const FASTAPI_PORT = Number(process.env.FASTAPI_PORT || 8000);

function hasBackendDeps(venvDir: string): boolean {
  const isWin = process.platform === 'win32';
  const uvicornCandidates = isWin
    ? [path.join(venvDir, 'Scripts', 'uvicorn.exe'), path.join(venvDir, 'bin', 'uvicorn')]
    : [path.join(venvDir, 'bin', 'uvicorn'), path.join(venvDir, 'Scripts', 'uvicorn.exe')];
  return uvicornCandidates.some((c) => fs.existsSync(c));
}

function findVenvExecutable(backendDir: string, rootDir: string, toolName: 'python' | 'alembic'): string | null {
  const isWin = process.platform === 'win32';
  const relCandidates = isWin
    ? [`Scripts/${toolName}.exe`, `bin/${toolName}`]
    : [`bin/${toolName}`, `Scripts/${toolName}.exe`];

  const venvDirs = [
    path.join(backendDir, '.venv'),
    path.join(backendDir, 'venv'),
    path.join(rootDir, '.venv'),
    path.join(rootDir, 'venv'),
  ];

  // Prefer virtualenvs that actually have backend dependencies (uvicorn) installed
  const orderedVenvs = [
    ...venvDirs.filter((dir) => hasBackendDeps(dir)),
    ...venvDirs.filter((dir) => !hasBackendDeps(dir)),
  ];

  for (const venvDir of orderedVenvs) {
    for (const rel of relCandidates) {
      const candidate = path.join(venvDir, rel);
      if (fs.existsSync(candidate)) {
        return candidate;
      }
    }
  }
  return null;
}

function readEnvFileKeys(envFilePath: string): Record<string, string> {
  if (!fs.existsSync(envFilePath)) {
    return {};
  }
  const parsed: Record<string, string> = {};
  const lines = fs.readFileSync(envFilePath, 'utf-8').split(/\r?\n/);
  for (const line of lines) {
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith('#')) {
      continue;
    }
    const eqIdx = trimmed.indexOf('=');
    if (eqIdx <= 0) {
      continue;
    }
    const key = trimmed.slice(0, eqIdx).trim();
    const val = trimmed.slice(eqIdx + 1).trim();
    if (val) {
      parsed[key] = val;
    }
  }
  return parsed;
}

function startFastApiBackend(): ReturnType<typeof spawn> | null {
  const rootDir = process.cwd();
  const backendDir = path.resolve(rootDir, 'backend');
  if (!fs.existsSync(backendDir)) {
    console.warn('Backend directory not found; running frontend only.');
    return null;
  }

  const pythonBin =
    findVenvExecutable(backendDir, rootDir, 'python') ||
    (process.platform === 'win32' ? 'python' : 'python3');
  const alembicBin = findVenvExecutable(backendDir, rootDir, 'alembic');
  const fileEnv = readEnvFileKeys(path.join(backendDir, '.env'));

  const env: NodeJS.ProcessEnv = {
    ...process.env,
    PYTHONPATH: backendDir,
    ENVIRONMENT: process.env.ENVIRONMENT || fileEnv.ENVIRONMENT || 'development',
    ALLOW_DEV_FALLBACKS: process.env.ALLOW_DEV_FALLBACKS || fileEnv.ALLOW_DEV_FALLBACKS || 'true',
    STORAGE_PROVIDER: process.env.STORAGE_PROVIDER || fileEnv.STORAGE_PROVIDER || 'local',
    JWT_SECRET_KEY:
      process.env.JWT_SECRET_KEY ||
      fileEnv.JWT_SECRET_KEY ||
      crypto.randomBytes(48).toString('base64url'),
    ENCRYPTION_MASTER_KEY:
      process.env.ENCRYPTION_MASTER_KEY ||
      fileEnv.ENCRYPTION_MASTER_KEY ||
      crypto.randomBytes(32).toString('base64url'),
  };

  // Run Alembic migrations safely before booting FastAPI
  if (alembicBin) {
    const mig = spawnSync(alembicBin, ['-c', 'alembic.ini', 'upgrade', 'head'], {
      cwd: backendDir,
      env,
      stdio: 'inherit',
    });
    if (mig.status !== 0) {
      console.error('Alembic migration failed with exit code:', mig.status);
    }
  } else {
    const mig = spawnSync(pythonBin, ['-m', 'alembic', '-c', 'alembic.ini', 'upgrade', 'head'], {
      cwd: backendDir,
      env,
      stdio: 'inherit',
    });
    if (mig.status !== 0) {
      console.error('Alembic migration failed with exit code:', mig.status);
    }
  }

  const child = spawn(
    pythonBin,
    ['-m', 'uvicorn', 'app.main:app', '--host', FASTAPI_HOST, '--port', String(FASTAPI_PORT)],
    {
      cwd: backendDir,
      env,
      stdio: 'inherit',
    },
  );

  child.on('exit', (code) => {
    if (code !== null && code !== 0) {
      console.error(`FastAPI backend exited unexpectedly with code ${code}`);
    }
  });

  return child;
}

function proxyToFastApi(req: express.Request, res: express.Response): void {
  const headers: http.OutgoingHttpHeaders = {
    ...req.headers,
    host: `${FASTAPI_HOST}:${FASTAPI_PORT}`,
    'x-forwarded-host': req.headers.host || '',
    'x-forwarded-proto':
      (req.headers['x-forwarded-proto'] as string) || req.protocol || 'http',
  };

  const proxyReq = http.request(
    {
      hostname: FASTAPI_HOST,
      port: FASTAPI_PORT,
      path: req.originalUrl,
      method: req.method,
      headers,
    },
    (proxyRes) => {
      res.status(proxyRes.statusCode || 502);
      for (const [key, value] of Object.entries(proxyRes.headers)) {
        if (value !== undefined) {
          res.setHeader(key, value);
        }
      }
      proxyRes.pipe(res);
    },
  );

  proxyReq.on('error', (err) => {
    console.error('FastAPI proxy error:', err.message);
    if (!res.headersSent) {
      res.status(503).json({
        detail: 'Backend service is starting or unavailable.',
        error_code: 'BACKEND_UNAVAILABLE',
      });
    }
  });

  req.pipe(proxyReq);
}

async function bootstrap(): Promise<void> {
  const fastApiProc = startFastApiBackend();
  const app = express();
  app.set('trust proxy', true);

  app.use('/api', proxyToFastApi);
  app.use('/health', proxyToFastApi);

  const isProd = process.env.NODE_ENV === 'production';
  if (!isProd) {
    const vite = await createViteServer({
      server: {middlewareMode: true},
      appType: 'spa',
    });
    app.use(vite.middlewares);
  } else {
    const distDir = path.resolve(process.cwd(), 'dist');
    app.use(express.static(distDir));
    app.get('*', (_req, res) => {
      res.sendFile(path.join(distDir, 'index.html'));
    });
  }

  const server = app.listen(PORT, '0.0.0.0', () => {
    console.log(`TrustShare server listening on http://0.0.0.0:${PORT}`);
  });

  const shutdown = () => {
    server.close();
    if (fastApiProc && !fastApiProc.killed) {
      fastApiProc.kill('SIGTERM');
    }
    process.exit(0);
  };

  process.on('SIGINT', shutdown);
  process.on('SIGTERM', shutdown);
}

bootstrap().catch((err) => {
  console.error('Failed to start TrustShare server:', err);
  process.exit(1);
});
