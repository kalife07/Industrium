import { getTranslations } from "next-intl/server";
import Image from "next/image";

import { Block, LoadError } from "@/components/ui/block";
import { apiGet, attempt, type Schemas } from "@/lib/api";

import { DeleteDocument } from "./delete-document";
import { FileList } from "./file-list";
import { MAP_TYPES, PHOTO_TYPES, SCAN_TYPES, Upload } from "./upload";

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
              {url && <Picture url={url} name={fileName} fit="object-cover" />}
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

/** Shown whole, because what matters on a map may be at its edge. */
export async function PropertyMaps({ propertyId }: { propertyId: string }) {
  const maps = await ofProperty(propertyId, "PROPERTY_MAP");
  if (!maps) return <LoadError />;
  const t = await getTranslations("documents");
  return (
    <Block title={t("map")}>
      {maps.data.length === 0 ? (
        <p className="text-slate-600">{t("noMap")}</p>
      ) : (
        <ul className="grid gap-4 lg:grid-cols-2">
          {maps.data.map(({ id, url, fileName }) => (
            <li key={id} className="min-w-0">
              {url && <Picture url={url} name={fileName} fit="object-contain" />}
              <DeleteDocument id={id} name={fileName} />
            </li>
          ))}
        </ul>
      )}
      <Upload
        target={{ type: "PROPERTY_MAP", propertyId }}
        label={t("addMap")}
        accept={MAP_TYPES}
      />
    </Block>
  );
}

function Picture({ url, name, fit }: { url: string; name: string; fit: string }) {
  return (
    <a
      href={url}
      target="_blank"
      rel="noreferrer"
      className="relative block aspect-4/3 overflow-hidden rounded-lg bg-slate-100 focus-visible:outline-2 focus-visible:outline-blue-700"
    >
      {/* A short-lived private link, so it must not go through a shared image cache. */}
      <Image src={url} alt={name} fill unoptimized className={fit} />
    </a>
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
