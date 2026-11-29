import type { Metadata } from "next"
import { Suspense } from "react"
import { CircleCheckIcon, StoreIcon } from "lucide-react"
import { PageHeader } from "@/components/layout/page-header"
import { ActionButton } from "@/components/saakh/action-button"
import { ErrorState } from "@/components/saakh/error-state"
import { Badge } from "@/components/ui/badge"
import { Skeleton } from "@/components/ui/skeleton"
import { selectMerchant } from "@/lib/actions"
import { getMerchants } from "@/lib/api/queries"
import { currentMerchantId } from "@/lib/merchant"
import { getI18n } from "@/i18n/server"

export async function generateMetadata(): Promise<Metadata> {
  const { t } = await getI18n()
  return { title: t("profile.title") }
}

/** Demo profile: pick which merchant the app shows. One action per row (DESIGN.md §1.2). */
export default async function ProfilePage() {
  const { t } = await getI18n()
  return (
    <>
      <PageHeader title={t("profile.title")} backHref="/app" />
      <Suspense fallback={<ProfileSkeleton />}>
        <Profile />
      </Suspense>
    </>
  )
}

async function Profile() {
  const [res, current, { t }] = await Promise.all([getMerchants(), currentMerchantId(), getI18n()])
  if (!res) return <ErrorState message={t("errors.generic")} />
  const merchants = res.data

  return (
    <div className="flex flex-col gap-3 px-4 pt-4 pb-8">
      <p className="text-body">{t("profile.intro")}</p>
      <ul className="flex flex-col gap-3">
        {merchants.map((m) => {
          const selected = current === m.merchantId || (m.alias !== null && current === m.alias)
          return (
            <li key={m.merchantId} className="rounded-lg border bg-card p-4 shadow-card">
              <div className="flex items-start gap-3">
                <StoreIcon aria-hidden="true" className="mt-0.5 size-5 shrink-0 text-primary" />
                <div className="min-w-0 flex-1">
                  <h2 className="text-h2 text-primary">{m.shopName}</h2>
                  <p className="text-small text-muted-foreground">
                    {m.merchantName} · {m.area}
                  </p>
                  <p className="mt-1 flex flex-wrap gap-2">
                    <Badge variant="secondary">{t(`profile.segment.${m.segment}`)}</Badge>
                    <Badge variant="outline">{t(`profile.device.${m.deviceType}`)}</Badge>
                  </p>
                </div>
              </div>
              {selected ? (
                <p className="mt-3 flex items-center gap-2 text-saakh-success" role="status">
                  <CircleCheckIcon aria-hidden="true" className="size-5" />
                  {t("profile.current")}
                </p>
              ) : (
                <ActionButton
                  variant="outline"
                  className="mt-3 w-full"
                  action={selectMerchant.bind(null, m.merchantId)}
                  successMessage={t("profile.switched", { shop: m.shopName })}
                >
                  {t("profile.switch")}
                </ActionButton>
              )}
            </li>
          )
        })}
      </ul>
    </div>
  )
}

function ProfileSkeleton() {
  return (
    <div aria-busy="true" className="flex flex-col gap-3 px-4 pt-4">
      <Skeleton className="h-5 w-3/4" />
      {Array.from({ length: 4 }, (_, i) => (
        <Skeleton key={i} className="h-32 rounded-lg" />
      ))}
    </div>
  )
}
