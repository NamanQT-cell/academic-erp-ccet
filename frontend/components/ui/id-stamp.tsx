/**
 * The signature visual element of this design: roll numbers and admission
 * numbers rendered as a stamped, monospace tag — referencing the physical
 * admission stamps used in real college registrar offices.
 */
export function IdStamp({ children }: { children: React.ReactNode }) {
  return <span className="id-stamp">{children}</span>;
}