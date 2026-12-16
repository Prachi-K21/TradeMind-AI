import { Fragment } from 'react';

/**
 * Normalize simple inline LaTeX sequences occasionally returned by Gemini
 * (e.g. $\mathbf{-67.18\%}$, $\approx$, $\times$) into clean plain/bold text
 * so beginners never see raw TeX syntax.
 */
function normalizeSimpleLatex(input) {
  let out = String(input);

  // Convert $\mathbf{...}$ or $\textbf{...}$ into **...**
  out = out.replace(/\$\s*\\(?:mathbf|textbf)\{([^}]+)\}\s*\$/g, (_, inner) => `**${inner}**`);

  // Convert display $$...$$ expressions to readable text
  out = out.replace(/\$\$([^$]+)\$\$/g, (_, inner) =>
    inner
      .replace(/\\(?:mathbf|textbf)\{([^}]+)\}/g, '**$1**')
      .replace(/\\(?:text|mathrm|operatorname)\{([^}]+)\}/g, '$1')
      .replace(/\\frac\{([^}]+)\}\{([^}]+)\}/g, '($1 / $2)')
      .trim(),
  );

  // Convert remaining simple $...$ inline math expressions to readable text
  out = out.replace(/\$([^$\n]{1,120})\$/g, (match, inner) => {
    // Only unwrap expressions that look like LaTeX/math (avoid touching prose between two dollar prices)
    if (!/[\\^_{}=<>×÷]/.test(inner)) {
      return match;
    }
    return inner
      .replace(/\\(?:mathbf|textbf)\{([^}]+)\}/g, '**$1**')
      .replace(/\\(?:text|mathrm|operatorname)\{([^}]+)\}/g, '$1')
      .replace(/\\frac\{([^}]+)\}\{([^}]+)\}/g, '($1 / $2)');
  });

  // Clean common LaTeX escapes and symbols
  return out
    .replace(/\\%/g, '%')
    .replace(/\\\$/g, '$')
    .replace(/\\times\b/g, '×')
    .replace(/\\approx\b/g, '≈')
    .replace(/\\le\b|\\leq\b/g, '≤')
    .replace(/\\ge\b|\\geq\b/g, '≥')
    .replace(/\\pm\b/g, '±');
}

/**
 * Render inline **bold** and `code` spans cleanly without dangerouslySetInnerHTML.
 */
function renderInline(text, keyPrefix) {
  const normalized = normalizeSimpleLatex(text);
  const tokens = normalized.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
  return tokens.map((token, idx) => {
    const key = `${keyPrefix}-${idx}`;
    if (token.startsWith('**') && token.endsWith('**') && token.length > 4) {
      return (
        <strong key={key} className="font-semibold text-slate-100">
          {token.slice(2, -2)}
        </strong>
      );
    }
    if (token.startsWith('`') && token.endsWith('`') && token.length > 2) {
      return (
        <code
          key={key}
          className="quant-mono rounded bg-obsidian-950/90 px-1.5 py-0.5 text-[11px] text-accent-cyan-bright"
        >
          {token.slice(1, -1)}
        </code>
      );
    }
    return <Fragment key={key}>{token}</Fragment>;
  });
}

/**
 * Lightweight, safe markdown-style formatter for Gemini research replies.
 * Handles headings, bullet lists, numbered lists, and paragraphs using plain React nodes.
 */
export default function AssistantMessageText({ content }) {
  if (!content) return null;

  const lines = String(content).replace(/\r\n/g, '\n').split('\n');
  const blocks = [];
  let i = 0;

  while (i < lines.length) {
    const raw = lines[i];
    const trimmed = raw.trim();

    if (!trimmed) {
      i += 1;
      continue;
    }

    // Markdown heading (###, ##, #)
    const headingMatch = trimmed.match(/^(#{1,3})\s+(.+)$/);
    if (headingMatch) {
      blocks.push({
        type: 'heading',
        level: headingMatch[1].length,
        text: headingMatch[2],
      });
      i += 1;
      continue;
    }

    // Horizontal rule
    if (/^[-*_]{3,}$/.test(trimmed)) {
      blocks.push({ type: 'hr' });
      i += 1;
      continue;
    }

    // Unordered list (- item or * item)
    if (/^[-*•]\s+/.test(trimmed)) {
      const items = [];
      while (i < lines.length && /^[-*•]\s+/.test(lines[i].trim())) {
        items.push(lines[i].trim().replace(/^[-*•]\s+/, ''));
        i += 1;
      }
      blocks.push({ type: 'ul', items });
      continue;
    }

    // Ordered list (1. item)
    if (/^\d+\.\s+/.test(trimmed)) {
      const items = [];
      while (i < lines.length && /^\d+\.\s+/.test(lines[i].trim())) {
        items.push(lines[i].trim().replace(/^\d+\.\s+/, ''));
        i += 1;
      }
      blocks.push({ type: 'ol', items });
      continue;
    }

    // Paragraph (join consecutive plain lines)
    const paraLines = [];
    while (
      i < lines.length &&
      lines[i].trim() &&
      !/^(#{1,3})\s+/.test(lines[i].trim()) &&
      !/^[-*•]\s+/.test(lines[i].trim()) &&
      !/^\d+\.\s+/.test(lines[i].trim()) &&
      !/^[-*_]{3,}$/.test(lines[i].trim())
    ) {
      paraLines.push(lines[i].trim());
      i += 1;
    }
    blocks.push({ type: 'p', text: paraLines.join(' ') });
  }

  return (
    <div className="space-y-2.5 text-[13px] leading-relaxed text-slate-200">
      {blocks.map((block, idx) => {
        if (block.type === 'heading') {
          return (
            <h4
              key={idx}
              className={`font-semibold text-slate-100 ${
                block.level === 1 ? 'pt-1 text-sm' : 'pt-1 text-[13px]'
              }`}
            >
              {renderInline(block.text, `h-${idx}`)}
            </h4>
          );
        }

        if (block.type === 'hr') {
          return <hr key={idx} className="border-border-subtle/70" />;
        }

        if (block.type === 'ul') {
          return (
            <ul key={idx} className="list-disc space-y-1 pl-4 text-slate-200/95">
              {block.items.map((item, itemIdx) => (
                <li key={itemIdx}>{renderInline(item, `ul-${idx}-${itemIdx}`)}</li>
              ))}
            </ul>
          );
        }

        if (block.type === 'ol') {
          return (
            <ol key={idx} className="list-decimal space-y-1 pl-4 text-slate-200/95">
              {block.items.map((item, itemIdx) => (
                <li key={itemIdx}>{renderInline(item, `ol-${idx}-${itemIdx}`)}</li>
              ))}
            </ol>
          );
        }

        return (
          <p key={idx} className="text-slate-200/95">
            {renderInline(block.text, `p-${idx}`)}
          </p>
        );
      })}
    </div>
  );
}
