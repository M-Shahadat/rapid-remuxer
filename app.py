import streamlit as st
import subprocess
import os

def srt_to_vtt(srt_content):
    """SRT to WebVTT"""
    srt_string = srt_content.decode('utf-8')
    return "WEBVTT\n\n" + srt_string.replace(',', '.')

def multiplex_soft_subs(video_path, srt_path, output_filename="localized_video.mp4"):
    """Injects SRT file into an MP4 container, force stream mapping."""
    
    # ENVIRONMENT ROUTER: Use local binary if it exists, otherwise use global system binary
    ffmpeg_cmd = './ffmpeg' if os.path.exists('./ffmpeg') else 'ffmpeg'
    
    command = [
        # './ffmpeg',           
        ffmpeg_cmd,
        '-y',                 
        '-i', video_path,     
        '-i', srt_path,       
        '-map', '0:v',        
        '-map', '0:a?',       
        '-map', '1:s',        
        '-c:v', 'copy',       
        '-c:a', 'copy',       
        '-c:s', 'mov_text',
        '-metadata:s:s:0', 'language=eng',     
        '-metadata:s:s:0', 'handler_name=English',
        '-disposition:s:0', 'default+forced', 
        output_filename       
    ]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        raise Exception(f"FFmpeg Error: {result.stderr}")
    return output_filename

# --- UI ---
st.set_page_config(page_title="Rapid Remuxer", page_icon="⚡")
st.title("Rapid Remuxer")
st.write("Instant Remuxing and Multiplexing soft subtitles over videos directly in your browser.")


if 'final_video_bytes' not in st.session_state:
    st.session_state.final_video_bytes = None

uploaded_video = st.file_uploader("1. Upload Video (MP4)", type=["mp4"])
uploaded_srt = st.file_uploader("2. Upload Subtitle File (.srt)", type=["srt"])

if uploaded_video and uploaded_srt:
    
    st.subheader("Browser View")
    
    st.markdown("""
    <style>
        video::cue {
            background: transparent !important;
            color: #ffffff;
            font-family: "Trebuchet MS", "Lucida Grande", sans-serif;
            font-size: 2.8rem;
            font-weight: bold;
            text-shadow: 
                2px 2px 0 #000, 
                -2px -2px 0 #000, 
                2px -2px 0 #000, 
                -2px 2px 0 #000,
                0px 2px 4px rgba(0,0,0,0.8);
        }
    </style>
    """, unsafe_allow_html=True)
    
    vtt_data = srt_to_vtt(uploaded_srt.getvalue())
    
    st.video(
        uploaded_video, 
        format="video/mp4", 
        subtitles={"Custom Subs": vtt_data}
    )
    
    st.divider()
    st.subheader("Export File")
    
    # Button
    if st.button("Process & Remux Video"):
        with st.spinner("Remuxing with FFmpeg..."):
            temp_video = "temp_input.mp4"
            temp_srt = "temp_subs.srt"
            
            with open(temp_video, "wb") as v_file:
                v_file.write(uploaded_video.getbuffer())
            with open(temp_srt, "wb") as s_file:
                s_file.write(uploaded_srt.getbuffer())
                
            try:
                final_file = multiplex_soft_subs(temp_video, temp_srt)
                
                with open(final_file, "rb") as final:
                    st.session_state.final_video_bytes = final.read()
                
                os.remove(temp_video)
                os.remove(temp_srt)
                os.remove(final_file)
                
                st.success("Remuxing complete! File is ready for download.")
                
            except Exception as e:
                st.error(str(e))

    if st.session_state.final_video_bytes is not None:
        st.download_button(
            label="Download Multiplexed Video",
            data=st.session_state.final_video_bytes,
            file_name="localized_video.mp4",
            mime="video/mp4"
        )