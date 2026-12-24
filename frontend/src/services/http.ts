import { characters, type CharacterId } from "@/lib/characters";
import {
  ApiError,
  type ApiClient,
  type User,
  type Product,
  type Wallet,
  type Subscription,
  type Entry,
  type Order,
  type Sku,
  type Conversation,
  type Message,
  type Report,
  type AiScenario,
  type CommunityCharacter,
  type Memory,
  type SubscriptionAttempt,
  type AdminCharacter,
  type AdminCharacterUpdate,
  type AdminEvents,
} from "./types";
import { SseParser } from "./sse";

export class HttpApiClient implements ApiClient {
  private base: string;
  constructor(base: string) {
    this.base = base.replace(/\/+$/, "");
  }
  private csrf: string | null = null;
  setCsrfToken(token: string | null) {
    this.csrf = token;
  }
  private async ensureCsrf() {
    if (this.csrf) return;
    let response: Response;
    try {
      response = await fetch(`${this.base}/auth/csrf`, { credentials: "include" });
    } catch {
      throw new ApiError("network", 0);
    }
    const body = await response.json().catch(() => null);
    if (!response.ok) {
      throw new ApiError(
        body?.code ?? `http_${response.status}`,
        response.status,
        body?.request_id,
      );
    }
    this.csrf = response.headers.get("X-CSRF-Token") ?? body?.csrf_token ?? null;
    if (!this.csrf) throw new ApiError("csrf_unavailable", 503);
  }
  private async request<T>(path: string, init: RequestInit = {}): Promise<T> {
    const headers = new Headers(init.headers);
    headers.set("Content-Type", "application/json");
    if (init.method && init.method !== "GET") await this.ensureCsrf();
    if (this.csrf && init.method && init.method !== "GET") headers.set("X-CSRF-Token", this.csrf);
    let response: Response;
    try {
      response = await fetch(this.base + path, { ...init, headers, credentials: "include" });
    } catch {
      throw new ApiError("network", 0);
    }
    if (response.status === 204) return undefined as T;
    const rotatedCsrf = response.headers.get("X-CSRF-Token");
    if (rotatedCsrf) this.csrf = rotatedCsrf;
    const body = await response.json().catch(() => null);
    if (!response.ok)
      throw new ApiError(
        body?.code ?? `http_${response.status}`,
        response.status,
        body?.request_id,
      );
    return body as T;
  }
  async me() {
    try {
      return await this.request<User>("/users/me");
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) return null;
      throw e;
    }
  }
  login(email: string, password: string) {
    return this.request<User>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
  }
  register(email: string, password: string, ageConfirmed: boolean, termsAccepted: boolean) {
    return this.request<User>("/auth/register", {
      method: "POST",
      body: JSON.stringify({
        email,
        password,
        age_confirmed: ageConfirmed,
        terms_accepted: termsAccepted,
      }),
    });
  }
  async logout() {
    try {
      await this.request<void>("/auth/logout", { method: "POST" });
    } finally {
      this.csrf = null;
    }
  }
  products() {
    return this.request<Product[]>("/billing/products");
  }
  async catalogue() {
    const rows = await this.request<
      Array<{
        id: CharacterId;
        name: string;
        category: string;
        image?: string;
        customDescription?: string | null;
        personality?: string | null;
      }>
    >("/characters");
    return rows.map((row) => {
      const art = characters.find((c) => c.id === row.id);
      return {
        id: row.id,
        name: row.name,
        category: row.category,
        image: row.image ?? art?.image ?? "",
        tone: art?.tone ?? "electric",
        description: row.customDescription ?? null,
        personality: row.personality ?? null,
      };
    });
  }
  async wallet() {
    const wallet = await this.request<Wallet>("/wallet");
    wallet.subscription = await this.request<Wallet["subscription"]>("/billing/subscription");
    return wallet;
  }
  entries() {
    return this.request<Entry[]>("/wallet/transactions");
  }
  orders(): Promise<Order[]> {
    return this.request<Order[]>("/billing/orders");
  }
  async checkout(sku: Sku, key: string) {
    const result = await this.request<{ checkout_url: string; order_id: string }>(
      "/billing/checkout",
      {
        method: "POST",
        headers: { "Idempotency-Key": key },
        body: JSON.stringify({ sku }),
      },
    );
    const order = await this.order(result.order_id);
    return { ...order, checkoutUrl: result.checkout_url };
  }
  async subscriptionCheckout(key: string) {
    const result = await this.request<{ checkout_url: string }>("/billing/subscription/checkout", {
      method: "POST",
      headers: { "Idempotency-Key": key },
    });
    return { checkoutUrl: result.checkout_url };
  }
  subscriptionAttempt(id: string) {
    return this.request<SubscriptionAttempt>(
      `/billing/subscription/attempts/${encodeURIComponent(id)}`,
    );
  }
  cancelSubscription(key: string) {
    return this.request<Subscription>("/billing/subscription/cancel", {
      method: "POST",
      headers: { "Idempotency-Key": key },
    });
  }
  order(id: string) {
    return this.request<Order>(`/billing/orders/${encodeURIComponent(id)}`);
  }
  async portal() {
    const r = await this.request<{ portal_url: string }>("/billing/portal", { method: "POST" });
    const url = new URL(r.portal_url);
    if (
      url.protocol !== "https:" ||
      url.hostname !== "billing.stripe.com" ||
      url.port ||
      url.username ||
      url.password
    )
      throw new ApiError("portal_url_invalid", 503);
    return r.portal_url;
  }
  simulatePayment(): Promise<Order> {
    return Promise.reject(new ApiError("integration_pending", 501));
  }
  subscriptionAction(): Promise<Wallet> {
    return Promise.reject(new ApiError("integration_pending", 501));
  }
  conversations() {
    return this.request<Conversation[]>("/conversations");
  }
  async conversation(id: string) {
    const c = await this.request<Conversation>(`/conversations/${encodeURIComponent(id)}`);
    c.messages = await this.request<Message[]>(`/conversations/${encodeURIComponent(id)}/messages`);
    return c;
  }
  createConversation(characterId: CharacterId) {
    return this.request<Conversation>("/conversations", {
      method: "POST",
      body: JSON.stringify({ character_id: characterId }),
    });
  }
  deleteConversation(id: string) {
    return this.request<void>(`/conversations/${encodeURIComponent(id)}`, { method: "DELETE" });
  }
  async send(
    id: string,
    content: string,
    key: string,
    signal: AbortSignal,
    onChunk: (text: string) => void,
    _lang?: string,
    _scenario?: AiScenario,
  ): Promise<Message> {
    await this.ensureCsrf();
    const headers = new Headers({
      "Content-Type": "application/json",
      Accept: "text/event-stream",
      "Idempotency-Key": key,
    });
    if (this.csrf) headers.set("X-CSRF-Token", this.csrf);
    let res: Response;
    try {
      res = await fetch(`${this.base}/conversations/${encodeURIComponent(id)}/messages`, {
        method: "POST",
        credentials: "include",
        headers,
        signal,
        body: JSON.stringify({ content }),
      });
    } catch {
      throw new ApiError("network", 0);
    }
    if (!res.ok) {
      const error = await res.json().catch(() => null);
      throw new ApiError(error?.code ?? `http_${res.status}`, res.status, error?.request_id);
    }
    if (!res.body) throw new ApiError("network", 0);
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let text = "";
    let final: Message | null = null;
    const parser = new SseParser();
    const processEvent = (event: { event?: string; data: string }) => {
      if (!event.data) return;
      let payload: {
        delta?: string;
        message?: Message;
        code?: string;
        request_id?: string;
        refunded?: boolean;
      };
      try {
        payload = JSON.parse(event.data);
      } catch {
        throw new ApiError("stream_invalid", 503);
      }
      if (event.event === "error")
        throw new ApiError(
          payload.code ?? "ai_failure",
          503,
          payload.request_id,
          payload.refunded ?? false,
        );
      if (payload.delta) {
        text += payload.delta;
        onChunk(text);
      }
      if (event.event === "done" && payload.message) final = payload.message;
    };
    try {
      while (true) {
        const { done, value } = await reader.read();
        for (const event of parser.push(decoder.decode(value, { stream: !done }), done))
          processEvent(event);
        if (done) break;
      }
    } catch (error) {
      if (error instanceof ApiError) throw error;
      if (signal.aborted) throw new ApiError("generation_canceled", 499);
      throw new ApiError("network", 0);
    } finally {
      await reader.cancel().catch(() => undefined);
      reader.releaseLock();
    }
    if (!final) throw new ApiError("stream_incomplete", 503);
    return final;
  }
  memory(id: string, action: "toggle" | "clear" | "reset") {
    return this.request<Conversation>(`/conversations/${encodeURIComponent(id)}/memory`, {
      method: "POST",
      body: JSON.stringify({ action }),
    });
  }
  report(characterId: CharacterId, reason: string) {
    return this.request<Report>("/reports", {
      method: "POST",
      body: JSON.stringify({ character_id: characterId, reason }),
    });
  }
  block(characterId: CharacterId) {
    return this.request<void>(`/blocked/${encodeURIComponent(characterId)}`, { method: "POST" });
  }
  blocked() {
    return this.request<CharacterId[]>("/blocked");
  }
  reports() {
    return this.request<Report[]>("/admin/reports");
  }
  moderate(id: string, status: Report["status"]) {
    return this.request<void>(`/admin/reports/${encodeURIComponent(id)}`, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    });
  }
  adminCatalogue() {
    return this.request<AdminCharacter[]>("/admin/catalogue");
  }
  updateCatalogueCharacter(id: CharacterId, input: AdminCharacterUpdate) {
    return this.request<AdminCharacter>(`/admin/catalogue/${encodeURIComponent(id)}`, {
      method: "PATCH",
      body: JSON.stringify(input),
    });
  }
  adminEvents() {
    return this.request<AdminEvents>("/admin/events");
  }
  memories() {
    return this.request<Memory[]>("/memories");
  }
  updateMemory(id: string, content: string, importance: number) {
    return this.request<Memory>(`/memories/${encodeURIComponent(id)}`, {
      method: "PATCH",
      body: JSON.stringify({ content, importance }),
    });
  }
  deleteMemory(id: string) {
    return this.request<void>(`/memories/${encodeURIComponent(id)}`, { method: "DELETE" });
  }
  communityCharacters() {
    return this.request<CommunityCharacter[]>("/characters/mine");
  }
  createCharacter(input: Omit<CommunityCharacter, "id" | "workflowStatus" | "published">) {
    return this.request<CommunityCharacter>("/characters", {
      method: "POST",
      body: JSON.stringify({
        name: input.name,
        category: input.category,
        description: input.description,
        personality: input.personality,
        background: input.background,
        initial_greeting: input.initialGreeting,
        avatar_ref: input.avatarRef,
        visibility: input.visibility,
      }),
    });
  }
  submitCharacter(id: string) {
    return this.request<CommunityCharacter>(`/characters/mine/${encodeURIComponent(id)}/submit`, {
      method: "POST",
    });
  }
  archiveCharacter(id: string) {
    return this.request<CommunityCharacter>(`/characters/mine/${encodeURIComponent(id)}/archive`, {
      method: "POST",
    });
  }
  exportData() {
    return this.request<unknown>("/users/me/export");
  }
  reset() {
    return this.request<void>("/users/me", { method: "DELETE" });
  }
}
