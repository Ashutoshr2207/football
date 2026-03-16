import { NgModule } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';

import { VideoUploadComponent } from './video-upload.component';

@NgModule({
  declarations: [VideoUploadComponent],
  imports: [CommonModule, FormsModule],
  exports: [VideoUploadComponent],
})
export class VideoUploadModule {}

