"use client";

import React, { useState, useEffect } from "react";
import { useAuth } from "@/app/AuthContext";
import { useRouter } from "next/navigation";
import RoadmapRenderer from "./RoadmapRenderer";
import { generateRoadmapPDF } from '@/lib/pdfExport';

const API_BASE_URL = "http://localhost:8000";

interface Roadmap {
  id: number;
  name: string;
  focus_area: string;
  timeline: string;
  challenge: string;
  priority: string;
  weekly_time: string;
  learning_style: string;
  roadmap: string;
  created_at: string;
}

export default function Dashboard() {
  const [roadmaps, setRoadmaps] = useState<Roadmap[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedRoadmap, setSelectedRoadmap] = useState<Roadmap | null>(null);
  const [deleting, setDeleting] = useState<number | null>(null);
  const [downloading, setDownloading] = useState<number | null>(null);

  const { token, logout } = useAuth();
  const router = useRouter();

  useEffect(() => {
    fetchRoadmaps();
  }, []);

  const fetchRoadmaps = async () => {
    try {
      setIsLoading(true);
      const response = await fetch(`${API_BASE_URL}/api/roadmaps`, {
        headers: {
          Authorization: `Bearer ${token}`,
        },
      });

      if (!response.ok) {
        throw new Error(`Failed to fetch roadmaps: ${response.status}`);
      }

      const data = await response.json();
      setRoadmaps(data);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load roadmaps");
    } finally {
      setIsLoading(false);
    }
  };

  const deleteRoadmap = async (id: number) => {
    if (!window.confirm("Are you sure you want to delete this roadmap?")) {
      return;
    }

    try {
      setDeleting(id);
      const response = await fetch(`${API_BASE_URL}/api/roadmaps/${id}`, {
        method: "DELETE",
        headers: {
          Authorization: `Bearer ${token}`,
        },
      });

      if (!response.ok) {
        throw new Error("Failed to delete roadmap");
      }

      setRoadmaps(roadmaps.filter((r) => r.id !== id));
      setSelectedRoadmap(null);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete roadmap");
    } finally {
      setDeleting(null);
    }
  };

  const downloadRoadmapPDF = async (roadmap: Roadmap) => {
    try {
      setDownloading(roadmap.id);

      const formatDate = (dateString: string) => {
        const date = new Date(dateString);
        return date.toLocaleDateString("en-US", {
          year: "numeric",
          month: "long",
          day: "numeric",
        });
      };

      generateRoadmapPDF({
        filename: `${roadmap.focus_area
          .replace(/\s+/g, "-")
          .toLowerCase()}-roadmap`,
        title: roadmap.focus_area,
        subtitle: `A ${roadmap.timeline} personalized learning roadmap`,
        content: roadmap.roadmap,
        metadata: {
          challenge: roadmap.challenge,
          timeframe: roadmap.timeline,
          learningStyle: roadmap.learning_style,
          createdDate: formatDate(roadmap.created_at),
        },
      });
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to download PDF"
      );
    } finally {
      setDownloading(null);
    }
  };

  const formatDate = (dateString: string) => {
    const date = new Date(dateString);
    return date.toLocaleDateString("en-US", {
      year: "numeric",
      month: "short",
      day: "numeric",
    });
  };

  if (isLoading) {
    return (
      <div className="flex items-center justify-center min-h-screen">
        <div className="text-center">
          <div className="inline-block w-8 h-8 border-4 border-indigo-600 border-t-transparent rounded-full animate-spin mb-4"></div>
          <p className="text-gray-600">Loading your roadmaps...</p>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gray-50">
      {/* Header */}
      <div className="bg-white shadow">
        <div className="max-w-7xl mx-auto px-8 py-6 flex justify-between items-center">
          <div>
            <h1 className="text-3xl font-bold text-gray-900">My Roadmaps</h1>
            <p className="text-gray-600 mt-1">
              {roadmaps.length} roadmap{roadmaps.length !== 1 ? "s" : ""} created
            </p>
          </div>
          <div className="flex gap-3">
            <button
              onClick={() => router.push("/roadmap")}
              className="px-4 py-2 bg-indigo-600 text-white rounded-md hover:bg-indigo-700 font-medium transition"
            >
              + New Roadmap
            </button>
            <button
              onClick={logout}
              className="px-4 py-2 text-gray-700 border border-gray-300 rounded-md hover:bg-gray-50 font-medium transition"
            >
              Logout
            </button>
          </div>
        </div>
      </div>

      <div className="max-w-7xl mx-auto px-8 py-8">
        {error && (
          <div className="mb-6 rounded-md bg-red-50 p-4 border border-red-200">
            <p className="text-sm text-red-700">{error}</p>
          </div>
        )}

        {roadmaps.length === 0 ? (
          <div className="text-center py-12">
            <p className="text-gray-600 mb-4">No roadmaps yet. Create your first one!</p>
            <button
              onClick={() => router.push("/roadmap")}
              className="inline-block px-6 py-3 bg-indigo-600 text-white rounded-md hover:bg-indigo-700 font-medium transition"
            >
              Create Roadmap
            </button>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {roadmaps.map((roadmap) => (
              <div
                key={roadmap.id}
                className="bg-white rounded-lg shadow hover:shadow-lg transition cursor-pointer"
                onClick={() => setSelectedRoadmap(roadmap)}
              >
                <div className="p-6">
                  <h3 className="text-lg font-semibold text-gray-900 mb-2">
                    {roadmap.focus_area}
                  </h3>
                  <p className="text-sm text-gray-600 mb-4 line-clamp-2">
                    {roadmap.challenge}
                  </p>

                  <div className="space-y-2 mb-4">
                    <div className="flex justify-between text-sm">
                      <span className="text-gray-600">Timeframe:</span>
                      <span className="font-medium text-gray-900">
                        {roadmap.timeline}
                      </span>
                    </div>
                    <div className="flex justify-between text-sm">
                      <span className="text-gray-600">Learning Style:</span>
                      <span className="font-medium text-gray-900">
                        {roadmap.learning_style}
                      </span>
                    </div>
                    <div className="flex justify-between text-sm">
                      <span className="text-gray-600">Created:</span>
                      <span className="font-medium text-gray-900">
                        {formatDate(roadmap.created_at)}
                      </span>
                    </div>
                  </div>

                  <div className="border-t pt-4 flex gap-2">
                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        setSelectedRoadmap(roadmap);
                      }}
                      className="flex-1 px-3 py-2 bg-indigo-50 text-indigo-700 rounded hover:bg-indigo-100 text-sm font-medium transition"
                    >
                      View
                    </button>
                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        deleteRoadmap(roadmap.id);
                      }}
                      disabled={deleting === roadmap.id}
                      className="px-3 py-2 bg-red-50 text-red-700 rounded hover:bg-red-100 text-sm font-medium disabled:opacity-50 transition"
                    >
                      {deleting === roadmap.id ? "..." : "Delete"}
                    </button>
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Roadmap Detail Modal */}
      {selectedRoadmap && (
        <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center p-4 z-50">
          <div className="bg-white rounded-lg max-w-4xl max-h-[90vh] overflow-y-auto w-full">
            {/* Modal Header */}
            <div className="sticky top-0 bg-white border-b px-6 py-4 flex justify-between items-center">
              <div>
                <h2 className="text-2xl font-bold text-gray-900">
                  {selectedRoadmap.focus_area}
                </h2>
                <p className="text-sm text-gray-600 mt-1">
                  {selectedRoadmap.timeline} • {selectedRoadmap.learning_style}{" "}
                  style
                </p>
              </div>
              <button
                onClick={() => setSelectedRoadmap(null)}
                className="text-gray-500 hover:text-gray-700 text-2xl font-bold"
              >
                ×
              </button>
            </div>

            {/* Modal Content */}
            <div className="p-6">
              {/* Metadata */}
              <div className="bg-gray-50 p-4 rounded-md mb-6">
                <div className="grid grid-cols-2 gap-4 text-sm">
                  <div>
                    <p className="text-gray-600">Challenge</p>
                    <p className="font-medium text-gray-900 mt-1">
                      {selectedRoadmap.challenge}
                    </p>
                  </div>
                  <div>
                    <p className="text-gray-600">Priority</p>
                    <p className="font-medium text-gray-900 mt-1">
                      {selectedRoadmap.priority}
                    </p>
                  </div>
                  <div>
                    <p className="text-gray-600">Weekly Time</p>
                    <p className="font-medium text-gray-900 mt-1">
                      {selectedRoadmap.weekly_time} hours
                    </p>
                  </div>
                  <div>
                    <p className="text-gray-600">Created</p>
                    <p className="font-medium text-gray-900 mt-1">
                      {formatDate(selectedRoadmap.created_at)}
                    </p>
                  </div>
                </div>
              </div>

              {/* Formatted Roadmap */}
              <RoadmapRenderer
                content={selectedRoadmap.roadmap}
                learningStyle={selectedRoadmap.learning_style}
              />

              {/* Action Buttons */}
              <div className="mt-6 flex gap-3">
                <button
                  onClick={() => setSelectedRoadmap(null)}
                  className="flex-1 px-4 py-3 bg-gray-200 text-gray-900 rounded-md hover:bg-gray-300 font-medium transition"
                >
                  Close
                </button>
                <button
                  onClick={() => downloadRoadmapPDF(selectedRoadmap)}
                  disabled={downloading === selectedRoadmap.id}
                  className="px-4 py-3 bg-green-600 text-white rounded-md hover:bg-green-700 font-medium disabled:opacity-50 transition"
                >
                  {downloading === selectedRoadmap.id
                    ? "Downloading..."
                    : "⬇️ Download PDF"}
                </button>
                <button
                  onClick={() => deleteRoadmap(selectedRoadmap.id)}
                  disabled={deleting === selectedRoadmap.id}
                  className="px-4 py-3 bg-red-600 text-white rounded-md hover:bg-red-700 font-medium disabled:opacity-50 transition"
                >
                  {deleting === selectedRoadmap.id ? "Deleting..." : "🗑️ Delete"}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}