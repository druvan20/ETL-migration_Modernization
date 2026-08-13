import { ChevronLeft, ChevronRight } from 'lucide-react';

import styles from './Pagination.module.scss';

type PaginationProps = {
  currentPage: number;
  onPageChange: (page: number) => void;
  pageSize: number;
  totalItems: number;
};

function buildPageItems(currentPage: number, totalPages: number) {
  if (totalPages <= 5) {
    return Array.from({ length: totalPages }, (_, index) => index + 1);
  }

  if (currentPage <= 3) {
    return [1, 2, 3, 'ellipsis', totalPages] as const;
  }

  if (currentPage >= totalPages - 2) {
    return [1, 'ellipsis', totalPages - 2, totalPages - 1, totalPages] as const;
  }

  return [1, 'ellipsis-left', currentPage, 'ellipsis-right', totalPages] as const;
}

export function Pagination({ currentPage, onPageChange, pageSize, totalItems }: PaginationProps) {
  const totalPages = Math.max(1, Math.ceil(totalItems / pageSize));
  const startItem = totalItems === 0 ? 0 : (currentPage - 1) * pageSize + 1;
  const endItem = Math.min(currentPage * pageSize, totalItems);
  const pageItems = buildPageItems(currentPage, totalPages);

  return (
    <div className={styles.footer}>
      <p>
        Showing {startItem}-{endItem} of {totalItems}
      </p>
      <nav className={styles.pagination} aria-label="Pipeline pagination">
        <button disabled={currentPage === 1} onClick={() => onPageChange(currentPage - 1)} type="button">
          <ChevronLeft aria-hidden="true" size={18} />
          Prev
        </button>
        {pageItems.map((pageItem) =>
          typeof pageItem === 'number' ? (
            <button
              aria-current={pageItem === currentPage ? 'page' : undefined}
              className={pageItem === currentPage ? styles.active : undefined}
              key={pageItem}
              onClick={() => onPageChange(pageItem)}
              type="button"
            >
              {pageItem}
            </button>
          ) : (
            <span key={pageItem}>...</span>
          ),
        )}
        <button
          className={styles.next}
          disabled={currentPage === totalPages || totalItems === 0}
          onClick={() => onPageChange(currentPage + 1)}
          type="button"
        >
          Next
          <ChevronRight aria-hidden="true" size={18} />
        </button>
      </nav>
    </div>
  );
}
