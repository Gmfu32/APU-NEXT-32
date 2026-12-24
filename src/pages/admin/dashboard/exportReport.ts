// Turns the dashboard as it looks right now (with its filters) into a PDF report.
// The student directory is left out of the report so it carries counts, not names.

export async function downloadDashboardReport(element: HTMLElement, filters: string[], fileDate = new Date()): Promise<void> {
  const [{ toPng }, { jsPDF }] = await Promise.all([import('html-to-image'), import('jspdf')]);
  const sections = Array.from(element.querySelectorAll<HTMLElement>('[data-report-section]'));
  const targets = sections.length ? sections : [element];
  const pictures: HTMLImageElement[] = [];
  for (const target of targets) {
    const image = await toPng(target, {
      pixelRatio: 2,
      backgroundColor: '#ffffff',
      cacheBust: true,
      filter: (node) => !(node instanceof HTMLElement && node.dataset.export === 'skip'),
    });
    pictures.push(await new Promise<HTMLImageElement>((resolve, reject) => {
      const img = new Image();
      img.onload = () => resolve(img);
      img.onerror = reject;
      img.src = image;
    }));
  }

  const pdf = new jsPDF({ orientation: 'landscape', unit: 'mm', format: 'a4' });
  const pageWidth = pdf.internal.pageSize.getWidth();
  const pageHeight = pdf.internal.pageSize.getHeight();
  const margin = 12;
  const stamp = fileDate.toLocaleString(undefined, { day: 'numeric', month: 'long', year: 'numeric', hour: 'numeric', minute: '2-digit' });
  let page = 1;

  const header = () => {
    pdf.setFont('helvetica', 'bold');
    pdf.setFontSize(14);
    pdf.setTextColor(15, 23, 42);
    pdf.text('APU NEXT · Career Centre report', margin, margin + 2);
    pdf.setFont('helvetica', 'normal');
    pdf.setFontSize(9);
    pdf.setTextColor(100, 116, 139);
    pdf.text(`Generated ${stamp}`, pageWidth - margin, margin + 2, { align: 'right' });
    pdf.text(`Page ${page}`, pageWidth - margin, pageHeight - 6, { align: 'right' });
    if (page === 1) {
      const line = filters.length ? `Filters: ${filters.join(' · ')}` : 'Filters: none, every record is counted';
      const lines = pdf.splitTextToSize(line, pageWidth - margin * 2) as string[];
      pdf.text(lines, margin, margin + 8);
      return margin + 10 + lines.length * 4;
    }
    return margin + 8;
  };

  const usableWidth = pageWidth - margin * 2;
  let y = header();
  for (const picture of pictures) {
    let width = usableWidth;
    let height = picture.height * (width / picture.width);
    const room = pageHeight - margin - 6;
    if (height > room - (margin + 8)) { // taller than a page: shrink it to fit one page
      height = room - (margin + 8);
      width = picture.width * (height / picture.height);
    }
    if (y + height > room) {
      pdf.addPage();
      page += 1;
      y = header();
    }
    pdf.addImage(picture, 'PNG', margin + (usableWidth - width) / 2, y, width, height);
    y += height + 5;
  }
  const day = fileDate.toISOString().slice(0, 10);
  pdf.save(`apu-next-career-centre-report-${day}.pdf`);
}
