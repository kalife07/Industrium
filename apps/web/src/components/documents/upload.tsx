import { NextIntlClientProvider } from "next-intl";
import { getMessages } from "next-intl/server";

import { Uploader } from "./uploader";

// Phones turn their own photo formats into JPEG when only these are accepted.
export const PHOTO_TYPES = "image/jpeg,image/png,image/webp";
export const MAP_TYPES = "image/jpeg,image/png";
export const SCAN_TYPES = `application/pdf,${PHOTO_TYPES}`;

/** Runs in the browser, so it is given its texts. */
export async function Upload(props: React.ComponentProps<typeof Uploader>) {
  const { documents, form } = await getMessages();
  return (
    <NextIntlClientProvider messages={{ documents, form }}>
      <Uploader {...props} />
    </NextIntlClientProvider>
  );
}
