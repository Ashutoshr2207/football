import { Component, Input, OnInit } from '@angular/core';
import { LeaderboardService, LeaderboardRow } from '../../services/leaderboard.service';

@Component({
  selector: 'app-leaderboard-page',
  templateUrl: './leaderboard.component.html',
  styleUrls: ['./leaderboard.component.css'],
})
export class LeaderboardComponent implements OnInit {
  // Used only for the sample auth header gate; remove if you have auth interceptor.
  @Input() userId = '';

  sport: 'football' = 'football';
  loading = false;
  errorMessage = '';
  rows: LeaderboardRow[] = [];

  constructor(private readonly leaderboard: LeaderboardService) {}

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    this.loading = true;
    this.errorMessage = '';
    this.leaderboard
      .getLeaderboard({
        sport: this.sport,
        limit: 25,
        userIdHeader: this.userId || undefined,
      })
      .subscribe({
        next: (data) => {
          this.rows = Array.isArray(data) ? data : [];
          this.loading = false;
        },
        error: (err: unknown) => {
          this.errorMessage = err instanceof Error ? err.message : 'Failed to load leaderboard';
          this.loading = false;
        },
      });
  }

  trackByUserId(_: number, row: LeaderboardRow): string {
    return row.user_id;
  }
}

