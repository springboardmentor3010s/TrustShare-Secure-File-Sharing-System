import axios from "axios";

export const api = axios.create({
  baseURL:
    process.env.NEXT_PUBLIC_API_URL ||
    "http://127.0.0.1:8000",
  timeout: 5000,
});

export interface HealthResponse {
  status: string;
  service: string;
}

export async function checkBackendHealth() {
  const response = await api.get<HealthResponse>(
    "/api/v1/health"
  );

  return response.data;
}
