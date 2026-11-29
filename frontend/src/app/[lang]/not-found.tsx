import Link from "next/link"
import { Button } from "@/components/ui/button"
import { getI18n } from "@/i18n/server"

export default async function NotFound() {
  const { t, locale } = await getI18n()
  return (
    <main id="content" className="mx-auto flex min-h-dvh max-w-120 flex-col justify-center gap-3 px-4">
      <h1 className="text-h1 text-primary">{t("errors.notFoundTitle")}</h1>
      <p className="text-muted-foreground">{t("errors.notFoundBody")}</p>
      <Button asChild size="lg" className="mt-2 self-start">
        <Link href={`/${locale}/app`}>{t("errors.goHome")}</Link>
      </Button>
    </main>
  )
}
