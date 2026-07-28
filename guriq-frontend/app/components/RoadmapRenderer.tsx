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
    const lines = content.split("\n");
    const months: { title: string; steps: string[] }[] = [];
    let currentMonth = "";
    let currentSteps: string[] = [];

    lines.forEach((line) => {
      if (line.match(/^#{1,3}\s+(Month|Week)/i) || line.match(/^\*{2}Month/)) {
        if (currentMonth && currentSteps.length > 0) {
          months.push({ title: currentMonth, steps: currentSteps });
        }
        currentMonth = line.replace(/^#+\s+|\*{2}/g, "").trim();
        currentSteps = [];
      } else if (line.trim().startsWith("-") || line.trim().startsWith("•")) {
        currentSteps.push(line.replace(/^[-•]\s+/, "").trim());
      }
    });

    if (currentMonth && currentSteps.length > 0) {
      months.push({ title: currentMonth, steps: currentSteps });
    }

    return (
      <div className="space-y-6">
        {months.map((month, idx) => (
          <div key={idx} className="bg-indigo-50 border-l-4 border-indigo-600 p-4 rounded">
            <h3 className="text-lg font-bold text-indigo-900 mb-3">{month.title}</h3>
            <div className="bg-white rounded p-3 border border-indigo-200">
              <table className="w-full text-sm">
                <tbody>
                  {month.steps.map((step, stepIdx) => (
                    <tr key={stepIdx} className="border-b last:border-b-0">
                      <td className="py-2 px-3 text-indigo-600 font-semibold w-6">
                        {stepIdx + 1}.
                      </td>
                      <td className="py-2 px-3 text-gray-700">{step}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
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
      .map((line) => line.replace(/^[-•]\s+/, "").trim());

    return (
      <div className="space-y-3">
        <div className="text-sm text-gray-600 mb-4">
          ✓ Check off tasks as you complete them
        </div>
        {items.map((item, idx) => (
          <label key={idx} className="flex items-start gap-3 p-4 bg-green-50 border border-green-200 rounded cursor-pointer hover:bg-green-100 transition">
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
    const sections = content.split(/\n(?=#{1,3}\s+|\*{2})/);

    return (
      <div className="space-y-6">
        {sections.map((section, idx) => (
          <div key={idx} className="prose prose-sm max-w-none">
            {section.split("\n").map((line, lineIdx) => {
              if (line.match(/^#{3}/)) {
                return (
                  <h3 key={lineIdx} className="text-xl font-bold text-gray-900 mt-4 mb-2">
                    {line.replace(/^#+\s+/, "").trim()}
                  </h3>
                );
              }
              if (line.match(/^#{2}/) || line.match(/^\*{2}/)) {
                return (
                  <h2 key={lineIdx} className="text-2xl font-bold text-indigo-900 mt-6 mb-3">
                    {line.replace(/^#+\s+|\*{2}/g, "").trim()}
                  </h2>
                );
              }
              if (line.trim().startsWith("-") || line.trim().startsWith("•")) {
                return (
                  <li key={lineIdx} className="text-gray-700 ml-4">
                    {line.replace(/^[-•]\s+/, "").trim()}
                  </li>
                );
              }
              if (line.trim()) {
                return (
                  <p key={lineIdx} className="text-gray-700 leading-relaxed">
                    {line.trim()}
                  </p>
                );
              }
              return null;
            })}
          </div>
        ))}
      </div>
    );
  };

  const renderMixed = () => {
    return (
      <div className="space-y-6">
        <div className="bg-gradient-to-r from-indigo-50 to-purple-50 rounded-lg p-6 border border-indigo-200">
          <div className="whitespace-pre-wrap text-gray-700 leading-relaxed font-mono text-sm">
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
          {learningStyle} Learning Style
        </span>
      </div>
      {getRenderer()}
    </div>
  );
}