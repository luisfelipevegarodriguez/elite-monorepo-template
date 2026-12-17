import Fastify from 'fastify';
import cors from '@fastify/cors';
import helmet from '@fastify/helmet';
import rateLimit from '@fastify/rate-limit';
import { afterEach, describe, expect, it } from 'vitest';
import { apiRoutes } from './routes/api.js';
import { healthRoutes } from './routes/health.js';

async function buildTestServer() {
  const server = Fastify({ logger: false });

  await server.register(helmet);
  await server.register(cors, { origin: false });
  await server.register(rateLimit, {
    max: 100,
    timeWindow: '1 minute',
  });
  await server.register(healthRoutes);
  await server.register(apiRoutes, { prefix: '/api/v1' });

  return server;
}

describe('API HTTP boundary', () => {
  let server: Awaited<ReturnType<typeof buildTestServer>> | undefined;

  afterEach(async () => {
    await server?.close();
    server = undefined;
  });

  it('returns a healthy response with a timestamp', async () => {
    server = await buildTestServer();

    const response = await server.inject({
      method: 'GET',
      url: '/health',
    });

    expect(response.statusCode).toBe(200);
    expect(response.json()).toEqual(
      expect.objectContaining({
        status: 'ok',
        timestamp: expect.any(String),
      }),
    );
  });

  it('exposes readiness separately from liveness', async () => {
    server = await buildTestServer();

    const response = await server.inject({
      method: 'GET',
      url: '/ready',
    });

    expect(response.statusCode).toBe(200);
    expect(response.json()).toEqual({ status: 'ready' });
  });

  it('serves the versioned status endpoint', async () => {
    server = await buildTestServer();

    const response = await server.inject({
      method: 'GET',
      url: '/api/v1/status',
    });

    expect(response.statusCode).toBe(200);
    expect(response.json()).toEqual(
      expect.objectContaining({
        message: 'Elite Monorepo API v1',
      }),
    );
  });

  it('rejects unknown routes instead of returning application data', async () => {
    server = await buildTestServer();

    const response = await server.inject({
      method: 'GET',
      url: '/api/v1/does-not-exist',
    });

    expect(response.statusCode).toBe(404);
    expect(response.json()).toEqual(
      expect.objectContaining({ error: 'Not Found' }),
    );
  });

  it('rejects unsupported methods on read-only endpoints', async () => {
    server = await buildTestServer();

    const response = await server.inject({
      method: 'POST',
      url: '/api/v1/status',
    });

    expect(response.statusCode).toBe(404);
  });
});
