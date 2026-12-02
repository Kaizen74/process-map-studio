import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { getOutline, saveOutline } from "../api/outline";
import type { SectionChoice } from "../lib/outline";

const outlineKey = (sourceId: string) => ["sources", sourceId, "outline"] as const;

/** A document's outline (R1b): its sections and what a draft reads of them. */
export function useOutline(sourceId: string | null, enabled = true) {
  return useQuery({
    queryKey: outlineKey(sourceId ?? ""),
    queryFn: () => getOutline(sourceId ?? ""),
    enabled: Boolean(sourceId) && enabled,
  });
}

/** Save what to read; an empty list reads the whole document again. The passages' "Not read"
 * marks, the share cited and the draft's estimate change with it. */
export function useSaveOutline(sourceId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (sections: SectionChoice[]) => saveOutline(sourceId, sections),
    onSuccess: (outline) => {
      client.setQueryData(outlineKey(sourceId), outline);
      void client.invalidateQueries({ queryKey: ["sources", sourceId, "segments"] });
      void client.invalidateQueries({ queryKey: ["draft-estimate"] });
    },
  });
}
