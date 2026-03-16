import { Injectable } from '@angular/core';
import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { catchError, Observable, throwError } from 'rxjs';

export interface LeaderboardRow {
  user_id: string;
  athlete_name: string;
  score: number;
  sport: string;
}

@Injectable({ providedIn: 'root' })
export class LeaderboardService {
  private readonly baseUrl = '';

  constructor(private readonly http: HttpClient) {}

  getLeaderboard(params: { sport?: string; limit?: number; userIdHeader?: string }): Observable<LeaderboardRow[]> {
    const sport = (params.sport || 'football').trim().toLowerCase();
    const limit = params.limit ?? 25;
    const qp = `?sport=${encodeURIComponent(sport)}&limit=${encodeURIComponent(String(limit))}`;

    return this.http
      .get<LeaderboardRow[]>(`${this.baseUrl}/api/leaderboard${qp}`, {
        headers: params.userIdHeader ? { 'X-User-Id': params.userIdHeader } : {},
      })
      .pipe(
        catchError((err: HttpErrorResponse) => {
          const message =
            (err.error && typeof err.error === 'object' && 'message' in err.error && (err.error as any).message) ||
            err.message ||
            'Failed to load leaderboard';
          return throwError(() => new Error(String(message)));
        })
      );
  }
}

