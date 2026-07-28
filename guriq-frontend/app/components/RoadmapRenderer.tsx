"use client";

import React from "react";

interface RoadmapRendererProps {
  content: string;
  learningStyle: string;
}

export default function RoadmapRenderer({
  content,
  learningStyle,
}: RoadmapRendererProps) {
  const renderVisual = () => {
    // Parse months from content, handling emojis and various formats
    const lines = content.split("\n");
    const months: { title: string; steps: string[] }[] = [];
    let currentMonth = "";
    let currentSteps: string[] = [];
    let inTable = false;

    lines.forEach((line) => {
      // Match headings with optional emoji: "## 📅 Month 1" or "## Month 1"
      if (line.match(/^#{1,3}\s+[📅🎯]?\s*(Month|Week)\s+\d+/i)) {
        if (currentMonth && currentSteps.length > 0) {
          months.push({ title: currentMonth, steps: currentSteps });
        }
        // Remove markdown and emoji from title
        currentMonth = line
          .replace(/^#+\s+/, "")
          .replace(/[📅🎯]\s*/, "")
          .trim();
        currentSteps = [];
        inTable = false;
      } else if (line.includes("|") && line.includes("---")) {
        // Table separator detected
        inTable = true;
      } else if (inTable && line.includes("|") && !line.includes("---")) {
        // Parse table rows
        const cells = line.split("|").filter((cell) => cell.trim());
        if (cells.length > 1) {
          // Skip header row and first column (Step number)
          const content = cells.slice(1).join(" - ").trim();
          if (content && !content.match(/^What to Do|Time/i)) {
            currentSteps.push(content);
          }
        }
      } else if (
        (line.trim().startsWith("-") || line.trim().startsWith("•")) &&
        !inTable
      ) {
        // Bullet points
        currentSteps.push(line.replace(/^[-•]\s+/, "").trim());
      } else if (line.match(/^\d+️⃣/) || line.match(/^#{4}/)) {
        // Step indicators or subheadings
        const step = line
          .replace(/^\d+️⃣\s+/, "")
          .replace(/^#+\s+/, "")
          .trim();
        if (step) currentSteps.push(step);
      }
    });

    if (currentMonth && currentSteps.length > 0) {
      months.push({ title: currentMonth, steps: currentSteps });
    }

    if (months.length === 0) {
      // Fallback: show content as-is if parsing fails
      return (
        <div className="bg-gradient-to-r from-indigo-50 to-purple-50 rounded-lg p-6 border border-indigo-200">
          <div className="whitespace-pre-wrap text-gray-700 leading-relaxed text-sm">
            {content}
          </div>
        </div>
      );
    }

    return (
      <div className="space-y-6">
        {months.map((month, idx) => (
          <div
            key={idx}
            className="bg-indigo-50 border-l-4 border-indigo-600 p-4 rounded"
          >
            <h3 className="text-lg font-bold text-indigo-900 mb-3">
              {month.title}
            </h3>
            <div className="bg-white rounded p-3 border border-indigo-200">
              <div className="space-y-2">
                {month.steps.map((step, stepIdx) => (
                  <div key={stepIdx} className="flex gap-3 py-2">
                    <div className="text-indigo-600 font-semibold w-6">
                      {stepIdx + 1}.
                    </div>
                    <div className="text-gray-700">{step}</div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        ))}
      </div>
    );
  };

  const renderHandsOn = () => {
    const lines = content.split("\n");
    const items = lines
      .filter((line) => line.trim().startsWith("-") || line.trim().startsWith("•"))
      .map((line) => line.replace(/^[-•]\s+/, "").trim())
      .filter((item) => item.length > 5); // Filter out very short lines

    if (items.length === 0) {
      // Fallback
      return renderMixed();
    }

    return (
      <div className="space-y-3">
        <div className="text-sm text-gray-600 mb-4 p-3 bg-green-50 rounded">
          ✓ Check off tasks as you complete them
        </div>
        {items.map((item, idx) => (
          <label
            key={idx}
            className="flex items-start gap-3 p-4 bg-green-50 border border-green-200 rounded cursor-pointer hover:bg-green-100 transition"
          >
            <input
              type="checkbox"
              className="mt-1 w-5 h-5 text-green-600 rounded cursor-pointer"
            />
            <span className="text-gray-700 flex-1">{item}</span>
          </label>
        ))}
      </div>
    );
  };

  const renderReading = () => {
    return (
      <div className="space-y-6 prose prose-sm max-w-none">
        {content.split("\n\n").map((paragraph, idx) => {
          if (paragraph.match(/^#{1,3}/)) {
            // Heading
            const level = paragraph.match(/^#+/)?.[0].length || 2;
            const text = paragraph
              .replace(/^#+\s+/, "")
              .replace(/[📅🎯]\s*/, "")
              .trim();
            const headingClass =
              level === 1
                ? "text-3xl font-bold text-gray-900 mt-6 mb-3"
                : level === 2
                ? "text-2xl font-bold text-indigo-900 mt-6 mb-3"
                : "text-xl font-bold text-gray-900 mt-4 mb-2";

            return (
              <div key={idx} className={headingClass}>
                {text}
              </div>
            );
          }

          if (paragraph.includes("|")) {
            // Table: render as readable prose
            return (
              <div key={idx} className="bg-gray-50 p-4 rounded text-sm">
                <div className="whitespace-pre-wrap font-mono text-gray-700">
                  {paragraph}
                </div>
              </div>
            );
          }

          return (
            <p key={idx} className="text-gray-700 leading-relaxed">
              {paragraph}
            </p>
          );
        })}
      </div>
    );
  };

  const renderMixed = () => {
    return (
      <div className="space-y-6">
        <div className="bg-gradient-to-r from-indigo-50 to-purple-50 rounded-lg p-6 border border-indigo-200">
          <div className="whitespace-pre-wrap text-gray-700 leading-relaxed text-sm max-h-96 overflow-y-auto">
            {content}
          </div>
        </div>
      </div>
    );
  };

  const getRenderer = () => {
    switch (learningStyle?.toLowerCase()) {
      case "visual":
        return renderVisual();
      case "hands-on":
        return renderHandsOn();
      case "reading":
        return renderReading();
      case "mixed":
      default:
        return renderMixed();
    }
  };

  return (
    <div className="bg-white rounded-lg p-6 border border-gray-200">
      <div className="mb-4 pb-4 border-b border-gray-200">
        <span className="inline-block px-3 py-1 bg-indigo-100 text-indigo-800 rounded-full text-sm font-medium">
          📚 {learningStyle} Learning Style
        </span>
      </div>
      {getRenderer()}
    </div>
  );
}