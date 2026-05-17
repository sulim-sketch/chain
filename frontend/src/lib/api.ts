// Axios API client configured to communicate with the FastAPI backend.
import axios from "axios";

export type HealthResponse = {
  status: string;
  database: string;
};

export type Item = {
  id: number;
  name: string;
  description: string | null;
  created_at: string;
  updated_at: string;
};

export const api = axios.create({
  baseURL: process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000",
  headers: {
    "Content-Type": "application/json",
  },
});

api.interceptors.response.use(
  (response) => response,
  (error) => {
    const message =
      error.response?.data?.error?.message ??
      error.response?.data?.detail ??
      error.message ??
      "API 요청 중 오류가 발생했습니다.";
    return Promise.reject(new Error(message));
  },
);

export async function fetchHealth() {
  const { data } = await api.get<HealthResponse>("/api/health");
  return data;
}

export async function fetchItems() {
  const { data } = await api.get<Item[]>("/api/items");
  return data;
}

export async function createItem(payload: Pick<Item, "name" | "description">) {
  const { data } = await api.post<Item>("/api/items", payload);
  return data;
}
