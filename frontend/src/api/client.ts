import axios from "axios";

// In development, Vite proxies /api to localhost:8986
// In production, the built bundle is served by FastAPI at the same origin
const BASE_URL = "/api";

const client = axios.create({
  baseURL: BASE_URL,
  timeout: 30000,
  headers: { "Content-Type": "application/json" },
});

export default client;
