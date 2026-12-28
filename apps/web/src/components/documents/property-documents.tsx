import { NextIntlClientProvider } from "next-intl";
import { getLocale, getMessages, getTranslations } from "next-intl/server";
import Image from "next/image";

import { Block, LoadError } from "@/components/ui/block";
import { linkStyle } from "@/components/ui/styles";
import { getPathname } from "@/i18n/navigation";
import { apiGet, attempt, type Schemas } from "@/lib/api";

import { DeleteDocument } from "./delete-document";
import { Uploader } from "./uploader";

// Phones turn their own photo formats into JPEG when only these are accepted.
const PHOTO_TYPES = "image/jpeg,image/png,image/webp";
const SCAN_TYPES = `application/pdf,${PHOTO_TYPES}`;

const ofProperty = (propertyId: string, type: Schemas["DocumentType"]) =>
  attempt(apiGet("/api/v1/documents", { query: { propertyId, type, pageSize: 100 } }));

/** Runs in the browser, so it is given its texts. */
async function Upload(props: React.ComponentProps<typeof Uploader>) {
  const { documents, form } = await getMessages();
  return (
    <NextIntlClientProvider messages={{ documents, form }}>
      <Uploader {...props} />
    </NextIntlClientProvider>
  );
}

export async function PropertyPhotos({ propertyId }: { propertyId: string }) {
  const photos = await ofProperty(propertyId, "PROPERTY_PHOTO");
  if (!photos) return <LoadError />;
  const t = await getTranslations("documents");
  return (
    <Block title={t("photos")}>
      {photos.data.length === 0 ? (
        <p className="text-slate-600">{t("noPhotos")}</p>
      ) : (
        <ul className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-4">
          {photos.data.map(({ id, url, fileName }) => (
            <li key={id} className="min-w-0">
              {url && (
                <a
                  href={url}
                  target="_blank"
                  rel="noreferrer"
                  className="relative block aspect-4/3 overflow-hidden rounded-lg bg-slate-100 focus-visible:outline-2 focus-visible:outline-blue-700"
                >
                  {/* A short-lived private link, so it must not go through a shared image cache. */}
                  <Image src={url} alt={fileName} fill unoptimized className="object-cover" />
                </a>
              )}
              <DeleteDocument id={id} name={fileName} />
            </li>
          ))}
        </ul>
      )}
      <Upload
        target={{ type: "PROPERTY_PHOTO", propertyId }}
        label={t("addPhotos")}
        accept={PHOTO_TYPES}
        multiple
      />
    </Block>
  );
}

export async function TitleDeeds({ propertyId }: { propertyId: string }) {
  const deeds = await ofProperty(propertyId, "TITLE_DEED");
  if (!deeds) return <LoadError />;
  const t = await getTranslations("documents");
  const locale = await getLocale();
  return (
    <Block title={t("titleDeed")}>
      {deeds.data.length === 0 ? (
        <p className="text-slate-600">{t("noTitleDeed")}</p>
      ) : (
        <ul className="divide-y divide-slate-200">
          {deeds.data.map(({ id, fileName }) => (
            <li key={id} className="flex flex-wrap items-start justify-between gap-x-4 py-1">
              {/* Not a <Link>: it would be opened in advance, and each opening makes a new link. */}
              <a
                href={getPathname({ href: `/documents/${id}/open`, locale })}
                target="_blank"
                rel="noreferrer"
                className={`${linkStyle} min-w-0 py-2 wrap-anywhere`}
              >
                <bdi>{fileName}</bdi>
              </a>
              <DeleteDocument id={id} name={fileName} />
            </li>
          ))}
        </ul>
      )}
      <Upload
        target={{ type: "TITLE_DEED", propertyId }}
        label={t("addTitleDeed")}
        accept={SCAN_TYPES}
      />
    </Block>
  );
}
