import crypto from 'node:crypto';
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import {spawn} from 'node:child_process';
import express from 'express';
import {createServer as createViteServer} from 'vite';

const PORT = Number(process.env.PORT || 3000);
const FASTAPI_HOST = '127.0.0.1';
const FASTAPI_PORT = Number(process.env.FASTAPI_PORT || 8000);

function resolvePythonBin(backendDir: string): string {
  const venvPython = path.join(backendDir, '.venv', 'bin', 'python');
  if (fs.existsSync(venvPython)) {
    return venvPython;
  }
  return 'python3';
}

interface BackendController {
  stop: () => void;
}

function startFastApiBackend(): BackendController | null {
  const backendDir = path.resolve(process.cwd(), 'backend');
  if (!fs.existsSync(backendDir)) {
    console.warn('Backend directory not found; running frontend only.');
    return null;
  }

  const pythonBin = resolvePythonBin(backendDir);
  const env: NodeJS.ProcessEnv = {
    ...process.env,
    PYTHONPATH: backendDir,
    ENVIRONMENT: process.env.ENVIRONMENT || 'development',
    ALLOW_DEV_FALLBACKS: process.env.ALLOW_DEV_FALLBACKS || 'true',
    STORAGE_PROVIDER: process.env.STORAGE_PROVIDER || 'local',
    JWT_SECRET_KEY:
      process.env.JWT_SECRET_KEY || crypto.randomBytes(48).toString('base64url'),
    ENCRYPTION_MASTER_KEY:
      process.env.ENCRYPTION_MASTER_KEY || crypto.randomBytes(32).toString('base64url'),
  };

  let activeChild: ReturnType<typeof spawn> | null = null;
  let stopping = false;

  const launchUvicorn = () => {
    if (stopping) {
      return;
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
    activeChild = child;

    child.on('exit', (code) => {
      if (!stopping && code !== null && code !== 0) {
        console.error(`FastAPI backend exited unexpectedly with code ${code}`);
      }
    });
  };

  const alembicIni = path.join(backendDir, 'alembic.ini');
  if (fs.existsSync(alembicIni)) {
    const mig = spawn(pythonBin, ['-m', 'alembic', '-c', 'alembic.ini', 'upgrade', 'head'], {
      cwd: backendDir,
      env,
      stdio: 'inherit',
    });
    activeChild = mig;
    mig.on('error', (err) => {
      console.error('Failed to spawn Alembic migration process:', err.message);
      launchUvicorn();
    });
    mig.on('exit', (code) => {
      if (code !== 0) {
        console.error(`Alembic migration exited with code ${code}; proceeding to start FastAPI.`);
      }
      launchUvicorn();
    });
  } else {
    launchUvicorn();
  }

  return {
    stop: () => {
      stopping = true;
      if (activeChild && !activeChild.killed) {
        activeChild.kill('SIGTERM');
      }
    },
  };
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
  const backend = startFastApiBackend();
  const app = express();
  app.set('trust proxy', true);

  app.use('/api', proxyToFastApi);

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
    backend?.stop();
    process.exit(0);
  };

  process.on('SIGINT', shutdown);
  process.on('SIGTERM', shutdown);
}

bootstrap().catch((err) => {
  console.error('Failed to start TrustShare server:', err);
  process.exit(1);
});
