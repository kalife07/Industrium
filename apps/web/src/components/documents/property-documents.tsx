import { getTranslations } from "next-intl/server";
import Image from "next/image";

import { Block, LoadError } from "@/components/ui/block";
import { apiGet, attempt, type Schemas } from "@/lib/api";

import { DeleteDocument } from "./delete-document";
import { FileList } from "./file-list";
import { PHOTO_TYPES, SCAN_TYPES, Upload } from "./upload";

const ofProperty = (propertyId: string, type: Schemas["DocumentType"]) =>
  attempt(apiGet("/api/v1/documents", { query: { propertyId, type, pageSize: 100 } }));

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
  return (
    <Block title={t("titleDeed")}>
      <FileList files={deeds.data} empty={t("noTitleDeed")} />
      <Upload
        target={{ type: "TITLE_DEED", propertyId }}
        label={t("addTitleDeed")}
        accept={SCAN_TYPES}
      />
    </Block>
  );
}
