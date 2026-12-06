// 서비스 설정
// API_BASE_URL을 비워 두면 백엔드 없이 "로컬 테스트 모드"로 동작한다.
//   - 회원가입·로그인 정보가 이 브라우저(localStorage)에만 저장된다.
//   - 배포 후에는 API Gateway 주소를 넣는다.
//     예: "https://abc123.execute-api.ap-northeast-2.amazonaws.com"
window.CATCHCATCH_CONFIG = {
    API_BASE_URL: "https://ukg0ie96qe.execute-api.ap-northeast-2.amazonaws.com",

    // 캔버스 논리 크기 (제출 이미지 크기와 같다)
    CANVAS_LOGICAL_WIDTH: 700,
    CANVAS_LOGICAL_HEIGHT: 400
};
