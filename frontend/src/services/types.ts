import type { Character, CharacterId } from "@/lib/characters";

export type Sku = "free" | "starter" | "plus" | "premium";
export type PaymentScenario = "success" | "pending" | "declined" | "duplicate" | "canceled";
export interface Product {
  sku: Sku;
  name: string;
  priceCents: number;
  currency: "EUR";
  gems: number;
  subscription: boolean;
}
export interface User {
  id: string;
  email: string;
  admin: boolean;
}
export interface Subscription {
  status:
    | "free"
    | "pending"
    | "incomplete"
    | "incomplete_expired"
    | "trialing"
    | "active"
    | "past_due"
    | "unpaid"
    | "paused"
    | "canceled";
  currentPeriodStart?: string | null;
  currentPeriodEnd?: string | null;
  paidThroughAt?: string | null;
  renewsAt: string | null;
  cancelAtPeriodEnd: boolean;
  cancelAt?: string | null;
  checkoutPending?: boolean;
  lastInvoiceStatus?: string | null;
}
export interface Wallet {
  balance: number;
  subscription: Subscription;
  inReview: boolean;
}
export interface Entry {
  id: string;
  type: "welcome" | "purchase" | "subscription" | "message" | "restitution";
  amount: number;
  reference: string;
  createdAt: string;
  status: "completed";
}
export interface Order {
  id: string;
  sku: Sku;
  status: "pending" | "paid" | "failed" | "canceled" | "expired";
  paymentStatus?: "unpaid" | "paid" | "failed" | "no_payment_required" | string;
  fulfillmentStatus?: "pending" | "fulfilled" | string;
  gems: number;
  priceCents: number;
  checkoutUrl?: string;
  createdAt: string;
}
export interface SubscriptionAttempt {
  id: string;
  status: "pending" | "processing" | "fulfilled" | "review" | "failed" | "expired";
  gems: number;
  createdAt: string;
}
export interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  createdAt: string;
}
export interface Conversation {
  id: string;
  characterId: CharacterId;
  messages: Message[];
  updatedAt: string;
  memoryEnabled: boolean;
  summary: string;
  affinity: number;
  lastAffinityDay: string | null;
}
export interface Report {
  id: string;
  characterId: CharacterId;
  reason: string;
  status: "pending" | "reviewed" | "dismissed";
  createdAt: string;
}
export interface Memory {
  id: string;
  characterId: CharacterId | null;
  conversationId: string | null;
  type: string;
  content: string;
  importance: number;
  createdAt: string;
  updatedAt: string;
}
export interface CommunityCharacter {
  id: string;
  name: string;
  category: string;
  description: string;
  personality: string;
  background: string;
  initialGreeting: string;
  avatarRef: string;
  visibility: "private" | "unlisted" | "public";
  workflowStatus: "draft" | "pending_review" | "published" | "rejected" | "suspended" | "archived";
  published: boolean;
}
export type CharacterCategory = "tech" | "creative" | "productivity" | "story";
export interface AdminCharacter {
  id: CharacterId;
  name: string;
  category: string;
  customDescription: string | null;
  personality: string | null;
  personaVersion: string;
  published: boolean;
  updatedAt: string;
}
/** Only the fields present are changed; an empty text restores the original one. */
export interface AdminCharacterUpdate {
  name?: string;
  category?: CharacterCategory;
  description?: string;
  personality?: string;
}
export interface AdminWebhook {
  id: string;
  reference: string;
  eventType: string;
  status: "received" | "processing" | "retry" | "completed" | "failed" | "review";
  retryCount: number;
  errorCode: string | null;
  createdAt: string;
}
export interface AdminBlockedRequest {
  id: string;
  characterId: CharacterId;
  errorCode: string;
  refunded: boolean;
  createdAt: string;
}
export interface AdminAudit {
  id: string;
  action: string;
  entityType: string;
  entityId: string | null;
  createdAt: string;
}
export interface AdminEvents {
  webhooks: AdminWebhook[];
  blockedRequests: AdminBlockedRequest[];
  audit: AdminAudit[];
}
export type AiScenario = "success" | "failure" | "network";
export class ApiError extends Error {
  constructor(
    public code: string,
    public status = 0,
    public requestId?: string,
    public refunded = false,
  ) {
    super(code);
    this.name = "ApiError";
  }
}
export interface ApiClient {
  me(): Promise<User | null>;
  login(email: string, password: string): Promise<User>;
  register(
    email: string,
    password: string,
    ageConfirmed: boolean,
    termsAccepted: boolean,
  ): Promise<User>;
  logout(): Promise<void>;
  products(): Promise<Product[]>;
  catalogue(): Promise<Character[]>;
  wallet(): Promise<Wallet>;
  entries(): Promise<Entry[]>;
  orders(): Promise<Order[]>;
  checkout(sku: Sku, key: string): Promise<Order>;
  subscriptionCheckout(key: string): Promise<{ checkoutUrl: string }>;
  subscriptionAttempt(id: string): Promise<SubscriptionAttempt>;
  cancelSubscription(key: string): Promise<Subscription>;
  order(id: string): Promise<Order>;
  simulatePayment(id: string, scenario: PaymentScenario): Promise<Order>;
  subscriptionAction(action: "renew" | "fail" | "cancel"): Promise<Wallet>;
  portal(): Promise<string>;
  conversations(): Promise<Conversation[]>;
  conversation(id: string): Promise<Conversation>;
  createConversation(characterId: CharacterId): Promise<Conversation>;
  deleteConversation(id: string): Promise<void>;
  send(
    id: string,
    content: string,
    key: string,
    signal: AbortSignal,
    onChunk: (text: string) => void,
    lang: string,
    scenario?: AiScenario,
  ): Promise<Message>;
  memory(id: string, action: "toggle" | "clear" | "reset"): Promise<Conversation>;
  report(characterId: CharacterId, reason: string): Promise<Report>;
  block(characterId: CharacterId): Promise<void>;
  blocked(): Promise<CharacterId[]>;
  reports(): Promise<Report[]>;
  moderate(id: string, status: Report["status"]): Promise<void>;
  adminCatalogue(): Promise<AdminCharacter[]>;
  updateCatalogueCharacter(id: CharacterId, input: AdminCharacterUpdate): Promise<AdminCharacter>;
  adminEvents(): Promise<AdminEvents>;
  memories(): Promise<Memory[]>;
  updateMemory(id: string, content: string, importance: number): Promise<Memory>;
  deleteMemory(id: string): Promise<void>;
  communityCharacters(): Promise<CommunityCharacter[]>;
  createCharacter(
    input: Omit<CommunityCharacter, "id" | "workflowStatus" | "published">,
  ): Promise<CommunityCharacter>;
  submitCharacter(id: string): Promise<CommunityCharacter>;
  archiveCharacter(id: string): Promise<CommunityCharacter>;
  exportData(): Promise<unknown>;
  reset(): Promise<void>;
}
