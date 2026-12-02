import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { getRoleList, importFamilies, mapRolePhrase, previewFamilies, setLanesFromList } from "../api/roleList";

// A role list per unit (R1d; DECISIONS 121).
const roleListKey = (engagementId: string) => ["engagements", engagementId, "role-list"] as const;
const rolesKey = (engagementId: string) => ["engagements", engagementId, "roles"] as const;

export function useRoleList(engagementId: string) {
  return useQuery({ queryKey: roleListKey(engagementId), queryFn: () => getRoleList(engagementId) });
}

export function useSetLanesFromList(engagementId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (on: boolean) => setLanesFromList(engagementId, on),
    onSuccess: (list) => client.setQueryData(roleListKey(engagementId), list),
  });
}

/** Map a phrase to a lane (or dismiss it): the lane gains it as another name and the current
 * draft's waiting steps move into the lane, so the roles and the map are asked again. */
export function useMapRolePhrase(engagementId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, roleId, dismiss }: { id: string; roleId: string | null; dismiss?: boolean }) =>
      mapRolePhrase(id, { role_id: roleId, ...(dismiss ? { dismiss: true } : {}) }),
    onSuccess: (list) => {
      client.setQueryData(roleListKey(engagementId), list);
      void client.invalidateQueries({ queryKey: rolesKey(engagementId) });
      void client.invalidateQueries({ queryKey: ["versions"] });
    },
  });
}

export function usePreviewFamilies(engagementId: string) {
  return useMutation({ mutationFn: (file: unknown) => previewFamilies(engagementId, file) });
}

export function useImportFamilies(engagementId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ file, refs }: { file: unknown; refs: string[] }) => importFamilies(engagementId, file, refs),
    onSuccess: (applied) => {
      client.setQueryData(rolesKey(engagementId), applied.roles);
      void client.invalidateQueries({ queryKey: roleListKey(engagementId) });
    },
  });
}
