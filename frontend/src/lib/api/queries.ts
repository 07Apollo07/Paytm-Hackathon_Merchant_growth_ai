import "server-only"

/**
 * One function per screen. Paths and shapes are the Saakh API's (API/app/saakh/routes.py, models.py).
 * Merchant screens follow the merchant picked on the profile page (lib/merchant.ts).
 */
import type {
  AgentReply,
  BillReviewView,
  ConsoleView,
  CustomerSummary,
  DeviceView,
  HomeView,
  KhataView,
  MerchantSummary,
  MoneyView,
  OffersView,
  ReorderView,
  SoundboxView,
  StockView,
  WhatsAppView,
} from "@/types/api"
import { currentMerchantId, WHATSAPP_MERCHANT_ID } from "@/lib/merchant"
import { apiGet } from "./client"

async function m(path: string): Promise<string> {
  return `/merchants/${encodeURIComponent(await currentMerchantId())}${path}`
}

export const getMerchants = () => apiGet<MerchantSummary[]>("/merchants")
export const getHome = async () => apiGet<HomeView>(await m("/home"))
export const getStock = async () => apiGet<StockView>(await m("/stock"))
export const getCustomers = async () => apiGet<CustomerSummary[]>(await m("/customers"))
export const getBill = (billId: string) => apiGet<BillReviewView>(`/purchase-bills/${encodeURIComponent(billId)}`)
export const getKhata = async () => apiGet<KhataView>(await m("/khata"))
export const getReorder = async () => apiGet<ReorderView>(await m("/reorder-draft"))
export const getMoney = async () => apiGet<MoneyView>(await m("/money"))
export const getOffers = async () => apiGet<OffersView>(await m("/offers"))
export const getDevice = async () => apiGet<DeviceView>(await m("/device"))
export const getSoundbox = async () => apiGet<SoundboxView>(await m("/soundbox"))
/** The WhatsApp simulator always shows the "not eligible yet" story (Raju), whoever is selected. */
export const getWhatsApp = () =>
  apiGet<WhatsAppView>(`/merchants/${encodeURIComponent(WHATSAPP_MERCHANT_ID)}/whatsapp`)
export const getConsole = (days = 30) => apiGet<ConsoleView>(`/console?days=${days}`)

/** Brief Narrator: the morning brief in the AI's own words. The agent falls back by itself after
 * LLM_TIMEOUT_S (12 s), so allow a little more than that. text=null → keep the app's template. */
export const getAiBrief = async (language: string) =>
  apiGet<AgentReply>(`/ai${await m("/brief")}?language=${encodeURIComponent(language)}`, 15_000)
