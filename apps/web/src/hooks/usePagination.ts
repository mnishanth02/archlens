import { useState, useCallback } from "react";

interface UsePaginationOptions {
  initialPage?: number;
  initialPageSize?: number;
}

interface PaginationState {
  page: number;
  pageSize: number;
  setPage: (p: number) => void;
  setPageSize: (ps: number) => void;
  toParams: () => Record<string, string>;
}

export function usePagination(
  options?: UsePaginationOptions,
): PaginationState {
  const [page, setPage] = useState(options?.initialPage ?? 1);
  const [pageSize, setPageSizeState] = useState(
    options?.initialPageSize ?? 20,
  );

  const setPageSize = useCallback((ps: number) => {
    setPageSizeState(ps);
    setPage(1); // reset to first page on page size change
  }, []);

  const toParams = useCallback(
    () => ({
      page: String(page),
      page_size: String(pageSize),
    }),
    [page, pageSize],
  );

  return { page, pageSize, setPage, setPageSize, toParams };
}
