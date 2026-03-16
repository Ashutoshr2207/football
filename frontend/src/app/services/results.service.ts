import { Injectable } from '@angular/core';
import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { catchError, Observable, throwError } from 'rxjs';

export interface AthleteResult {
  user_id: string;
  video_id: string;
  filename: string;
  video_url: string;
  speed: number;
  balance: number;
  stride_length: number;
  overall_score: number;
  created_at: string;
}

@Injectable({ providedIn: 'root' })
export class ResultsService {
  private readonly baseUrl = '';

  constructor(private readonly http: HttpClient) {}

  getLatestResults(params: { userId: string; limit?: number; userIdHeader?: string }): Observable<AthleteResult[]> {
    const qp = params.limit ? `?limit=${encodeURIComponent(String(params.limit))}` : '';
    return this.http
      .get<AthleteResult[]>(`${this.baseUrl}/api/results/${encodeURIComponent(params.userId)}${qp}`, {
        headers: params.userIdHeader ? { 'X-User-Id': params.userIdHeader } : {},
      })
      .pipe(
        catchError((err: HttpErrorResponse) => {
          const message =
            (err.error && typeof err.error === 'object' && 'message' in err.error && (err.error as any).message) ||
            err.message ||
            'Failed to load results';
          return throwError(() => new Error(String(message)));
        })
      );
  }
}

