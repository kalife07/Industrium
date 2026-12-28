import { LanguageSwitcher } from "@/components/language-switcher";
import { SignOutButton } from "@/components/sign-out-button";
import { requireAccount } from "@/lib/auth/account";

export default async function LandlordLayout({ children }: LayoutProps<"/[locale]">) {
  const { me } = await requireAccount("landlord");
  return (
    <div className="min-h-dvh bg-slate-50">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-x-6 gap-y-2 px-5 py-3">
          <p className="text-lg font-semibold">
            <bdi>{me.organization.name}</bdi>
          </p>
          <div className="flex items-center gap-5">
            <LanguageSwitcher />
            <SignOutButton />
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-5 py-6">{children}</main>
    </div>
  );
}
