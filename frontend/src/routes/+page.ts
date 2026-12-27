import { redirect } from "@sveltejs/kit";

// Fontify beginnt im Katalog.
export const load = () => redirect(307, "/schriften");
